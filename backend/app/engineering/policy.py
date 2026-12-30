"""Change risk classification and approval requirements."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

LOW, MEDIUM, HIGH = "low", "medium", "high"
_ORDER = {LOW: 0, MEDIUM: 1, HIGH: 2}

HIGH_PATH_PATTERNS = [
    r"(^|/)\.github/workflows/",
    r"(^|/)(auth|security|crypto|payments?|billing|migrations?)(/|\.|_)",
    r"(^|/)Dockerfile",
    r"(^|/)\.env",
    r"\.(pem|key)$",
    r"(^|/)(infra|terraform|deploy|k8s)/",
    r"(^|/)(package-lock\.json|poetry\.lock|yarn\.lock)$",
]
MEDIUM_PATH_PATTERNS = [
    r"(^|/)(requirements[^/]*\.txt|package\.json|pyproject\.toml|setup\.py)$",
    r"(^|/)(config|settings)[^/]*\.(py|json|ya?ml|toml)$",
    r"(^|/)(routes|api)/",
    r"\.(sql)$",
]
HIGH_CONTENT_PATTERNS = [
    r"\bsubprocess\b", r"\bos\.system\b", r"\beval\(", r"\bexec\(",
    r"shell\s*=\s*True", r"(?i)\b(password|secret|api[_-]?key|token)\b\s*=",
    r"(?i)\bDROP\s+TABLE\b", r"(?i)\bDELETE\s+FROM\b", r"rm\s+-rf",
    r"BEGIN (RSA|EC|OPENSSH) PRIVATE KEY",
]
MEDIUM_LINE_THRESHOLD = 50
HIGH_LINE_THRESHOLD = 300
HIGH_FILE_THRESHOLD = 15
MEDIUM_FILE_THRESHOLD = 4


@dataclass
class RiskAssessment:
    level: str
    reasons: list[str] = field(default_factory=list)

    @property
    def requires_approval(self) -> bool:
        return require_approval(self.level)


def _changed_lines(diff: str) -> list[str]:
    return [l[1:] for l in diff.splitlines()
            if (l.startswith("+") and not l.startswith("+++"))
            or (l.startswith("-") and not l.startswith("---"))]


def classify_change_risk(changed_paths: Iterable[str], diff: str = "") -> RiskAssessment:
    paths = [p.replace("\\", "/") for p in changed_paths]
    level, reasons = LOW, []

    def bump(new: str, why: str) -> None:
        nonlocal level
        if _ORDER[new] > _ORDER[level]:
            level = new
        reasons.append(f"{new}: {why}")

    for p in paths:
        if ".." in p.split("/") or p.startswith("/"):
            bump(HIGH, f"suspicious path {p}")
        elif any(re.search(x, p) for x in HIGH_PATH_PATTERNS):
            bump(HIGH, f"sensitive path {p}")
        elif any(re.search(x, p) for x in MEDIUM_PATH_PATTERNS):
            bump(MEDIUM, f"config or interface path {p}")
    if len(paths) >= HIGH_FILE_THRESHOLD:
        bump(HIGH, f"{len(paths)} files changed")
    elif len(paths) >= MEDIUM_FILE_THRESHOLD:
        bump(MEDIUM, f"{len(paths)} files changed")

    lines = _changed_lines(diff)
    added = [l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    for pat in HIGH_CONTENT_PATTERNS:
        if any(re.search(pat, l) for l in added):
            bump(HIGH, f"diff adds risky pattern {pat}")
    if len(lines) >= HIGH_LINE_THRESHOLD:
        bump(HIGH, f"{len(lines)} lines changed")
    elif len(lines) >= MEDIUM_LINE_THRESHOLD:
        bump(MEDIUM, f"{len(lines)} lines changed")
    return RiskAssessment(level, reasons)


def require_approval(level: str) -> bool:
    """Medium and high risk changes need human approval. Unknown levels fail closed."""
    return level != LOW
