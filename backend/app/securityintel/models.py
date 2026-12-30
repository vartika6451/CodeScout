from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

SEVERITIES = ("info", "low", "medium", "high", "critical")


@dataclass
class Finding:
    id: str
    category: str
    severity: str
    file: str
    line_start: int
    line_end: int
    evidence: str
    confidence: str = "medium"
    status: str = "open"
    source: str = "rules"
    title: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Risk:
    """A forward-looking prediction. It is never a confirmed vulnerability."""

    id: str
    category: str
    evidence: list
    affected: list
    impact: str
    confidence: str
    horizon: str
    action: str
    probability: Optional[float] = None
    kind: str = "prediction"
    factors: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanResult:
    scanner: str
    status: str  # ok | unavailable | error
    findings: list = field(default_factory=list)
    detail: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d
