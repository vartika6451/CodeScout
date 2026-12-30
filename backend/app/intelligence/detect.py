"""Language and framework detection from file names and manifests."""

import json
import re
import tomllib
from pathlib import PurePosixPath

LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".cpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
}

# dependency name (lowercase) -> framework
FRAMEWORK_DEPENDENCIES = {
    "next": "nextjs",
    "react": "react",
    "vue": "vue",
    "express": "express",
    "@angular/core": "angular",
    "fastapi": "fastapi",
    "flask": "flask",
    "django": "django",
    "langgraph": "langgraph",
    "pytest": "pytest",
    "jest": "jest",
    "gin-gonic/gin": "gin",
    "actix-web": "actix",
}


def detect_language(path: str) -> str | None:
    return LANGUAGE_BY_EXTENSION.get(PurePosixPath(path).suffix.lower())


def detect_languages(paths: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for p in paths:
        lang = detect_language(p)
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    return counts


def _norm_name(name: str) -> str:
    return re.split(r"[\s\[<>=!~;@(]", name.strip(), maxsplit=1)[0].lower().replace("_", "-")


def parse_package_json(content: str) -> list[str]:
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    deps: list[str] = []
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        section = data.get(key)
        if isinstance(section, dict):
            deps.extend(str(k).lower() for k in section)
    return sorted(set(deps))


def parse_requirements(content: str) -> list[str]:
    deps = []
    for line in content.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        name = _norm_name(line)
        if name:
            deps.append(name)
    return sorted(set(deps))


def parse_pyproject(content: str) -> list[str]:
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        return []
    deps: list[str] = []
    project = data.get("project", {})
    for item in project.get("dependencies", []) or []:
        deps.append(_norm_name(str(item)))
    for group in (project.get("optional-dependencies", {}) or {}).values():
        deps.extend(_norm_name(str(i)) for i in group)
    poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
    deps.extend(k.lower().replace("_", "-") for k in poetry if k.lower() != "python")
    return sorted(set(d for d in deps if d))


def parse_go_mod(content: str) -> list[str]:
    deps = []
    for line in content.splitlines():
        m = re.match(r"\s*(?:require\s+)?([\w.\-]+\.[\w.\-]+/[\w./\-]+)\s+v[\w.\-+]+", line)
        if m:
            deps.append(m.group(1).lower())
    return sorted(set(deps))


def parse_cargo_toml(content: str) -> list[str]:
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        return []
    return sorted(set(data.get("dependencies", {}) or {}) | set(data.get("dev-dependencies", {}) or {}))


_MANIFEST_PARSERS = {
    "package.json": parse_package_json,
    "requirements.txt": parse_requirements,
    "pyproject.toml": parse_pyproject,
    "go.mod": parse_go_mod,
    "cargo.toml": parse_cargo_toml,
}


def extract_dependencies(manifests: dict[str, str]) -> dict[str, list[str]]:
    """Map manifest path -> dependency names. Unreadable manifests yield an empty list."""
    result: dict[str, list[str]] = {}
    for path, content in manifests.items():
        parser = _MANIFEST_PARSERS.get(PurePosixPath(path).name.lower())
        if parser:
            result[path] = parser(content)
    return result


def detect_frameworks(manifests: dict[str, str]) -> list[str]:
    """Detect frameworks and tooling from manifest contents (path -> text)."""
    found: set[str] = set()
    for path, deps in extract_dependencies(manifests).items():
        for dep in deps:
            for key, framework in FRAMEWORK_DEPENDENCIES.items():
                if dep == key or dep.startswith(key + "/") or ("/" in key and key in dep):
                    found.add(framework)
    for path in manifests:
        name = PurePosixPath(path).name.lower()
        if name == "dockerfile" or name.startswith("dockerfile."):
            found.add("docker")
        elif name in {"docker-compose.yml", "docker-compose.yaml", "compose.yaml"}:
            found.add("docker-compose")
        elif name == "pom.xml":
            found.add("maven")
        elif name in {"build.gradle", "build.gradle.kts"}:
            found.add("gradle")
        elif name == "go.mod":
            found.add("go-modules")
        elif name == "cargo.toml":
            found.add("cargo")
    return sorted(found)
