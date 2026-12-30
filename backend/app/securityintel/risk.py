"""Transparent risk predictions. Output is always kind='prediction', never a confirmed vulnerability."""
from __future__ import annotations

from .models import Finding, Risk

HIGH_IMPACT_HINTS = ("auth", "payment", "billing", "crypto", "session", "admin", "security")


def _band(score: int) -> str:
    return "high" if score >= 60 else "medium" if score >= 30 else "low"


def predict_risks(findings: list, files: list, test_files: list, new_endpoints: list = None) -> list:
    """files/test_files are repo-relative paths. new_endpoints are routes added in the change under review."""
    risks = []
    new_endpoints = new_endpoints or []
    unauth = {f.file for f in findings if f.category == "route-without-auth"}
    new_unauth = [e for e in new_endpoints if e in unauth]
    if new_unauth:
        factors = [{"factor": "new endpoints without auth dependency", "points": 40, "detail": new_unauth}]
        risks.append(Risk(
            id="risk-new-endpoint-no-auth", category="access-control",
            evidence=[f"route-without-auth finding in {p}" for p in new_unauth], affected=new_unauth,
            impact="unauthenticated access to new functionality", confidence="medium",
            horizon="next release", action="add an auth dependency to the new routes",
            probability=None, factors=factors))
    sec_tests = [t for t in test_files if "secur" in t.lower() or "auth" in t.lower()]
    if not sec_tests:
        risks.append(Risk(
            id="risk-no-security-tests", category="test-coverage",
            evidence=[f"{len(test_files)} test files, none mention security or auth"],
            affected=[], impact="security regressions may ship unnoticed", confidence="low",
            horizon="ongoing", action="add tests for auth and input validation",
            factors=[{"factor": "no security-focused tests", "points": 20}]))
    tested = " ".join(test_files).lower()
    weak = [p for p in files if any(h in p.lower() for h in HIGH_IMPACT_HINTS)
            and not p.lower().startswith("test") and
            p.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower() not in tested]
    if weak:
        risks.append(Risk(
            id="risk-high-impact-low-tests", category="test-coverage",
            evidence=[f"no test file name references {p}" for p in weak], affected=weak,
            impact="defects in sensitive modules are less likely to be caught", confidence="low",
            horizon="next 1-3 releases", action="add direct tests for these modules",
            factors=[{"factor": "high-impact module without matching test", "points": 15 * len(weak)}]))
    for r in risks:
        r.kind = "prediction"
    return risks


def score_findings(findings: list) -> dict:
    """Transparent 0-100 score of observed findings; every factor is listed."""
    weights = {"critical": 40, "high": 20, "medium": 8, "low": 2, "info": 0}
    factors = []
    total = 0
    for f in findings:
        w = weights.get(f.severity, 0)
        total += w
        factors.append({"finding": f.id, "category": f.category, "severity": f.severity, "points": w})
    capped = min(100, total)
    return {"score": capped, "band": _band(capped), "factors": factors,
            "method": "sum of severity weights (critical 40, high 20, medium 8, low 2), capped at 100"}
