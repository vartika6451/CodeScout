from pathlib import Path

from app.securityintel.report import build_report
from app.securityintel.risk import predict_risks
from app.securityintel.rules import scan_tree
from app.securityintel.scanners import run_all

ROOT = Path(__file__).parent / "fixtures" / "vulnerable_repo"

EXPECTED = {
    ("cors-wildcard-credentials", "app/main.py"),
    ("hardcoded-secret", "app/main.py"),
    ("route-without-auth", "app/main.py"),
    ("subprocess-shell-true", "app/main.py"),
    ("eval-exec", "app/main.py"),
    ("yaml-unsafe-load", "app/main.py"),
    ("sql-string-format", "app/main.py"),
    ("dockerfile-root", "Dockerfile"),
}


def test_rules_find_each_planted_vuln_with_lines():
    findings = scan_tree(str(ROOT))
    assert {(f.category, f.file) for f in findings} == EXPECTED
    for f in findings:
        assert f.line_start >= 1 and f.evidence


def test_safe_file_has_no_findings():
    assert not [f for f in scan_tree(str(ROOT)) if f.file == "app/safe.py"]


def test_risks_are_predictions():
    findings = scan_tree(str(ROOT))
    risks = predict_risks(findings, ["app/main.py", "app/auth.py"], ["tests/test_x.py"], ["app/main.py"])
    assert risks and all(r.kind == "prediction" for r in risks)
    assert {"risk-new-endpoint-no-auth", "risk-no-security-tests", "risk-high-impact-low-tests"} <= {r.id for r in risks}


def test_report_discloses_coverage(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    rep = build_report(scan_tree(str(ROOT)), run_all(str(ROOT)))
    assert rep["coverage"]["external_scanners_run"] == "0 of 5"
    assert len(rep["coverage"]["scanners_unavailable"]) == 5
    assert "not proof of safety" in rep["disclaimer"]
    assert rep["score"]["factors"]
