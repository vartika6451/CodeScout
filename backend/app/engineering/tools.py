"""Tool registry: schema validation, permissions, timeouts, allowlisted argv, audit."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Callable

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
          "array": list, "object": dict}


class ToolError(Exception):
    pass


class PermissionDenied(ToolError):
    pass


class ForbiddenCommand(ToolError):
    pass


class ToolTimeout(ToolError):
    pass


class ValidationError(ToolError):
    pass


@dataclass
class Tool:
    name: str
    schema: dict[str, dict[str, Any]]  # field -> {"type":..., "required":bool}
    permission: str
    handler: Callable[..., Any]
    timeout: float = 30.0


def validate_input(schema: dict[str, dict[str, Any]], data: dict[str, Any]) -> None:
    for key in data:
        if key not in schema:
            raise ValidationError(f"unexpected field {key}")
    for key, spec in schema.items():
        if key not in data:
            if spec.get("required", False):
                raise ValidationError(f"missing field {key}")
            continue
        expected = _TYPES[spec["type"]]
        v = data[key]
        if not isinstance(v, expected) or (spec["type"] in ("integer", "number") and isinstance(v, bool)):
            raise ValidationError(f"field {key} must be {spec['type']}")


class CommandAllowlist:
    """Allowlist of argv prefixes. Commands are argv lists, never strings, never a shell."""

    def __init__(self, allowed: list[list[str]]):
        self._allowed = [tuple(a) for a in allowed]

    def check(self, argv: Any) -> list[str]:
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
            raise ForbiddenCommand("command must be a non-empty argv list of strings")
        if any(c in a for a in argv for c in ("\n", "\x00")):
            raise ForbiddenCommand("control characters in argv")
        for prefix in self._allowed:
            if tuple(argv[:len(prefix)]) == prefix:
                return list(argv)
        raise ForbiddenCommand(f"command not allowlisted: {argv[0]}")


@dataclass
class ToolRegistry:
    allowlist: CommandAllowlist = field(default_factory=lambda: CommandAllowlist([]))
    audit_log: list[dict[str, Any]] = field(default_factory=list)
    _tools: dict[str, Tool] = field(default_factory=dict)

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ToolError(f"duplicate tool {tool.name}")
        self._tools[tool.name] = tool

    def _audit(self, tool: str, outcome: str, **detail: Any) -> None:
        self.audit_log.append({"ts": time.time(), "tool": tool, "outcome": outcome, **detail})

    def call(self, name: str, args: dict[str, Any], granted: set[str]) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            self._audit(name, "unknown_tool")
            raise ToolError(f"unknown tool {name}")
        if tool.permission not in granted:
            self._audit(name, "permission_denied")
            raise PermissionDenied(f"{name} requires {tool.permission}")
        try:
            validate_input(tool.schema, args)
        except ValidationError as exc:
            self._audit(name, "invalid_input", error=str(exc))
            raise
        try:
            result = tool.handler(**args)
        except ToolError as exc:
            self._audit(name, "rejected", error=str(exc))
            raise
        except Exception as exc:
            self._audit(name, "error", error=type(exc).__name__)
            raise
        self._audit(name, "ok")
        return result

    def run_command(self, argv: Any, cwd: str | None = None, timeout: float = 30.0) -> subprocess.CompletedProcess:
        try:
            checked = self.allowlist.check(argv)
        except ForbiddenCommand as exc:
            self._audit("run_command", "forbidden", argv=str(argv)[:200])
            raise
        try:
            proc = subprocess.run(checked, cwd=cwd, capture_output=True, text=True,
                                  timeout=timeout, shell=False)
        except subprocess.TimeoutExpired:
            self._audit("run_command", "timeout", argv=checked)
            raise ToolTimeout(f"command timed out after {timeout}s") from None
        self._audit("run_command", "ok" if proc.returncode == 0 else "nonzero",
                    argv=checked, returncode=proc.returncode)
        return proc
