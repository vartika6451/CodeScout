"""AST based Python structure extraction and call graph with edge confidence.

Confidence levels:
- verified: the target was resolved statically to a definition in the analysed
  files (same-module name, imported project name, self.method in own class).
- inferred: resolved by name heuristics only (e.g. obj.method() matching
  project methods named method). Never promoted to verified.
- unknown: target could not be resolved to any project definition.
"""

import ast
from collections import deque
from dataclasses import dataclass, field

VERIFIED = "verified"
INFERRED = "inferred"
UNKNOWN = "unknown"
_RANK = {VERIFIED: 2, INFERRED: 1, UNKNOWN: 0}

HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}


@dataclass(frozen=True)
class Edge:
    caller: str
    callee: str
    confidence: str
    file: str
    line: int


@dataclass
class Route:
    method: str
    path: str
    handler: str
    file: str
    line: int


@dataclass
class FunctionInfo:
    qualname: str  # module:func or module:Class.method
    name: str
    file: str
    line: int
    class_name: str | None = None


@dataclass
class ModuleInfo:
    module: str
    file: str
    imports: list[str] = field(default_factory=list)  # absolute module names
    functions: list[FunctionInfo] = field(default_factory=list)
    classes: dict[str, list[str]] = field(default_factory=dict)  # class -> method names
    routes: list[Route] = field(default_factory=list)
    # local alias -> (module, symbol or None)
    aliases: dict[str, tuple[str, str | None]] = field(default_factory=dict)


@dataclass
class PyGraph:
    modules: dict[str, ModuleInfo] = field(default_factory=dict)  # by file path
    edges: list[Edge] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # file -> syntax error

    def callers_of(self, qualname: str) -> list[Edge]:
        return [e for e in self.edges if e.callee == qualname]

    def callees_of(self, qualname: str) -> list[Edge]:
        return [e for e in self.edges if e.caller == qualname]

    def routes(self) -> list[Route]:
        return [r for m in self.modules.values() for r in m.routes]

    def impacted_files(self, changed_files: list[str]) -> dict[str, str]:
        """Files affected by changes, mapped to the weakest confidence on the best path.

        Follows reverse call edges and reverse import edges. Unknown edges are
        not followed, since they point at no definition.
        """
        module_to_file = {m.module: f for f, m in self.modules.items()}
        func_file = {fn.qualname: fn.file for m in self.modules.values() for fn in m.functions}
        reverse: dict[str, list[tuple[str, str]]] = {}  # file -> [(dependent file, conf)]
        for e in self.edges:
            if e.confidence == UNKNOWN or e.callee not in func_file:
                continue
            src = func_file.get(e.caller)
            dst = func_file[e.callee]
            if src and src != dst:
                reverse.setdefault(dst, []).append((src, e.confidence))
        for f, m in self.modules.items():
            for imp in m.imports:
                target = module_to_file.get(imp)
                if target and target != f:
                    reverse.setdefault(target, []).append((f, VERIFIED))

        best: dict[str, int] = {}
        queue: deque[tuple[str, int]] = deque()
        for c in changed_files:
            best[c] = 2
            queue.append((c, 2))
        while queue:
            f, rank = queue.popleft()
            if best.get(f, -1) > rank:
                continue
            for dep, conf in reverse.get(f, []):
                new = min(rank, _RANK[conf])
                if new > best.get(dep, -1):
                    best[dep] = new
                    queue.append((dep, new))
        names = {v: k for k, v in _RANK.items()}
        return {f: names[r] for f, r in best.items() if f not in changed_files}


def module_name(path: str) -> str:
    p = path.replace("\\", "/")
    if p.endswith(".py"):
        p = p[:-3]
    parts = [x for x in p.split("/") if x and x != "."]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve_relative(module: str, is_pkg: bool, level: int, name: str | None) -> str:
    base = module.split(".") if module else []
    if not is_pkg and base:
        base = base[:-1]
    if level > 1:
        base = base[: len(base) - (level - 1)] if len(base) >= level - 1 else []
    return ".".join(base + ([name] if name else []))


def _route_from_decorator(dec: ast.expr) -> tuple[str, str] | None:
    if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
        return None
    method = dec.func.attr.lower()
    if method not in HTTP_METHODS or not isinstance(dec.func.value, ast.Name):
        return None
    if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
        return method.upper(), dec.args[0].value
    for kw in dec.keywords:
        if kw.arg == "path" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return method.upper(), kw.value.value
    return None


def _collect_module(path: str, tree: ast.Module) -> ModuleInfo:
    mod = module_name(path)
    is_pkg = path.replace("\\", "/").endswith("__init__.py")
    info = ModuleInfo(module=mod, file=path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                info.imports.append(a.name)
                info.aliases[a.asname or a.name.split(".")[0]] = (
                    (a.name, None) if a.asname else (a.name.split(".")[0], None)
                )
        elif isinstance(node, ast.ImportFrom):
            target = (
                _resolve_relative(mod, is_pkg, node.level, node.module)
                if node.level
                else (node.module or "")
            )
            if not target:
                continue
            info.imports.append(target)
            for a in node.names:
                if a.name == "*":
                    continue
                info.aliases[a.asname or a.name] = (target, a.name)
                info.imports.append(f"{target}.{a.name}")

    def add_func(node: ast.AST, cls: str | None) -> None:
        assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        qual = f"{mod}:{cls + '.' if cls else ''}{node.name}"
        info.functions.append(FunctionInfo(qual, node.name, path, node.lineno, cls))
        if cls:
            info.classes.setdefault(cls, []).append(node.name)
        for dec in node.decorator_list:
            r = _route_from_decorator(dec)
            if r:
                info.routes.append(Route(r[0], r[1], qual, path, node.lineno))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_func(node, None)
        elif isinstance(node, ast.ClassDef):
            info.classes.setdefault(node.name, [])
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_func(sub, node.name)
    return info


def _calls_in(node: ast.AST):
    """Yield Call nodes in a function body, not descending into nested defs/classes."""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(n, ast.Call):
            yield n
        stack.extend(ast.iter_child_nodes(n))


def build_graph(files: dict[str, str]) -> PyGraph:
    """Build a PyGraph from {path: source}. Files that fail to parse are recorded in errors."""
    graph = PyGraph()
    trees: dict[str, ast.Module] = {}
    for path, src in files.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(src, filename=path)
        except (SyntaxError, ValueError) as e:
            graph.errors[path] = f"{type(e).__name__}: {e}"
            continue
        trees[path] = tree
        graph.modules[path] = _collect_module(path, tree)

    by_module = {m.module: m for m in graph.modules.values()}
    all_funcs = {fn.qualname for m in graph.modules.values() for fn in m.functions}
    methods_by_name: dict[str, list[str]] = {}
    for m in graph.modules.values():
        for fn in m.functions:
            if fn.class_name:
                methods_by_name.setdefault(fn.name, []).append(fn.qualname)

    seen: set[Edge] = set()

    def add(caller: str, callee: str, conf: str, path: str, line: int) -> None:
        e = Edge(caller, callee, conf, path, line)
        if e not in seen:
            seen.add(e)
            graph.edges.append(e)

    for path, tree in trees.items():
        info = graph.modules[path]
        defs: dict[str, ast.AST] = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defs[f"{info.module}:{node.name}"] = node
            elif isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        defs[f"{info.module}:{node.name}.{sub.name}"] = sub

        for caller, fnode in defs.items():
            cls = caller.split(":", 1)[1].split(".")[0] if "." in caller.split(":", 1)[1] else None
            for call in _calls_in(fnode):
                f = call.func
                line = call.lineno
                if isinstance(f, ast.Name):
                    name = f.id
                    local = f"{info.module}:{name}"
                    if local in all_funcs:
                        add(caller, local, VERIFIED, path, line)
                    elif name in info.aliases and info.aliases[name][1]:
                        mod_, sym = info.aliases[name]
                        target = f"{mod_}:{sym}"
                        if target in all_funcs:
                            add(caller, target, VERIFIED, path, line)
                        else:
                            add(caller, f"?:{name}", UNKNOWN, path, line)
                    else:
                        add(caller, f"?:{name}", UNKNOWN, path, line)
                elif isinstance(f, ast.Attribute):
                    attr = f.attr
                    base = f.value
                    if isinstance(base, ast.Name) and base.id in ("self", "cls") and cls:
                        target = f"{info.module}:{cls}.{attr}"
                        if target in all_funcs:
                            add(caller, target, VERIFIED, path, line)
                            continue
                    if isinstance(base, ast.Name) and base.id in info.aliases:
                        mod_, sym = info.aliases[base.id]
                        full = mod_ if sym is None else f"{mod_}.{sym}"
                        if full in by_module and f"{full}:{attr}" in all_funcs:
                            add(caller, f"{full}:{attr}", VERIFIED, path, line)
                            continue
                    candidates = methods_by_name.get(attr, [])
                    if candidates:
                        for c in candidates:
                            add(caller, c, INFERRED, path, line)
                    else:
                        add(caller, f"?:{attr}", UNKNOWN, path, line)
                else:
                    add(caller, "?:<dynamic>", UNKNOWN, path, line)
    return graph
