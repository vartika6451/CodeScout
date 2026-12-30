"""Deterministic built-in checks. Every finding carries file and line evidence."""
from __future__ import annotations

import ast
import hashlib
import os
import re

from .models import Finding

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
SECRET_RE = re.compile(
    r"""(?ix)(password|passwd|secret|api[_-]?key|token|access[_-]?key)\w*\s*[:=]\s*(['"])([^'"\s]{8,})\2""")
AWS_RE = re.compile(r"AKIA[0-9A-Z]{16}")
SQL_FMT_RE = re.compile(
    r"""(?i)\b(select|insert|update|delete)\b.*(%s|\{[^}]*\}|['"]\s*\+|%\s*\()""")
PLACEHOLDER = re.compile(r"(?i)(example|changeme|placeholder|your[_-]|<.*>|xxx)")
AUTH_HINTS = ("auth", "user", "token", "security", "permission", "login", "depends_on_user")


def _f(category, severity, path, line, evidence, title, confidence="medium", end=None):
    fid = hashlib.sha1(f"{category}|{path}|{line}".encode()).hexdigest()[:12]
    return Finding(id=fid, category=category, severity=severity, file=path,
                   line_start=line, line_end=end or line, evidence=evidence.strip()[:200],
                   confidence=confidence, source="rules", title=title)


def _name(node) -> str:
    if isinstance(node, ast.Attribute):
        return f"{_name(node.value)}.{node.attr}"
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return _name(node.func)
    return ""


def _kw(call, key):
    for k in call.keywords:
        if k.arg == key:
            return k.value
    return None


def _is_true(n) -> bool:
    return isinstance(n, ast.Constant) and n.value is True


def check_python(path: str, source: str) -> list:
    findings = []
    lines = source.splitlines()

    def ev(n):
        return lines[n.lineno - 1] if 0 < n.lineno <= len(lines) else ""

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = _name(node.func)
            if fn.startswith("subprocess.") and _is_true(_kw(node, "shell")):
                findings.append(_f("subprocess-shell-true", "high", path, node.lineno, ev(node),
                                   "subprocess called with shell=True", "high"))
            if fn in ("eval", "exec"):
                findings.append(_f("eval-exec", "high", path, node.lineno, ev(node),
                                   f"use of {fn}()", "high"))
            if fn == "yaml.load":
                loader = _kw(node, "Loader")
                if loader is None or "Safe" not in _name(loader):
                    findings.append(_f("yaml-unsafe-load", "high", path, node.lineno, ev(node),
                                       "yaml.load without SafeLoader", "high"))
            if fn.endswith(".execute") and node.args:
                a = node.args[0]
                if isinstance(a, ast.JoinedStr) or (isinstance(a, ast.BinOp) and isinstance(a.op, (ast.Mod, ast.Add))) \
                        or (isinstance(a, ast.Call) and _name(a.func).endswith(".format")):
                    findings.append(_f("sql-string-format", "high", path, node.lineno, ev(node),
                                       "SQL built with string formatting", "high"))
            if fn.endswith("add_middleware") and node.args and _name(node.args[0]).endswith("CORSMiddleware"):
                origins = _kw(node, "allow_origins")
                creds = _kw(node, "allow_credentials")
                if (isinstance(origins, (ast.List, ast.Tuple)) and
                        any(isinstance(e, ast.Constant) and e.value == "*" for e in origins.elts)
                        and _is_true(creds)):
                    findings.append(_f("cors-wildcard-credentials", "high", path, node.lineno,
                                       ev(node), "CORS allows any origin with credentials", "high"))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            route = None
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and _name(d.func).split(".")[-1] in (
                        "get", "post", "put", "delete", "patch") and _name(d.func).split(".")[0] in (
                        "app", "router"):
                    route = d
            if route is not None:
                dep_text = " ".join(
                    ast.dump(x).lower() for x in
                    list(node.args.defaults) + list(node.args.kw_defaults) + list(route.keywords)
                    if x is not None)
                has_dep = "depends" in dep_text or "security" in dep_text
                auth = has_dep and any(h in dep_text for h in AUTH_HINTS)
                if not auth:
                    findings.append(_f("route-without-auth", "medium", path, node.lineno,
                                       ev(node.decorator_list[0]) + " -> def " + node.name,
                                       "FastAPI route without auth dependency", "low"))
    for i, line in enumerate(lines, 1):
        m = SECRET_RE.search(line)
        if m and not PLACEHOLDER.search(m.group(3)) and "environ" not in line and "getenv" not in line:
            findings.append(_f("hardcoded-secret", "high", path, i, line, "Hardcoded secret", "medium"))
        elif AWS_RE.search(line):
            findings.append(_f("hardcoded-secret", "high", path, i, line, "AWS access key id", "high"))
    return findings


def check_dockerfile(path: str, source: str) -> list:
    user = None
    for i, line in enumerate(source.splitlines(), 1):
        s = line.strip()
        if s.upper().startswith("USER "):
            user = (s.split(None, 1)[1].strip(), i)
    if user is None:
        return [_f("dockerfile-root", "medium", path, 1, "no USER instruction (runs as root)",
                   "Container runs as root", "high")]
    if user[0].split(":")[0] in ("root", "0"):
        return [_f("dockerfile-root", "medium", path, user[1], f"USER {user[0]}",
                   "Container runs as root", "high")]
    return []


def check_text(path: str, source: str) -> list:
    out = []
    for i, line in enumerate(source.splitlines(), 1):
        if AWS_RE.search(line) or (SECRET_RE.search(line) and not PLACEHOLDER.search(line)):
            out.append(_f("hardcoded-secret", "high", path, i, line, "Hardcoded secret", "medium"))
    return out


def scan_file(path: str, source: str, rel: str = "") -> list:
    rel = rel or path
    base = os.path.basename(path)
    if base.endswith(".py"):
        return check_python(rel, source)
    if base == "Dockerfile" or base.startswith("Dockerfile."):
        return check_dockerfile(rel, source)
    if base.endswith((".env", ".ini", ".cfg", ".yml", ".yaml", ".json", ".toml")):
        return check_text(rel, source)
    return []


def scan_tree(root: str) -> list:
    findings = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            full = os.path.join(dirpath, name)
            try:
                with open(full, encoding="utf-8") as fh:
                    src = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            findings.extend(scan_file(full, src, os.path.relpath(full, root).replace(os.sep, "/")))
    return findings
