import json

from app.securityintel import osv
from app.securityintel.scanners import (
    BanditAdapter, GitleaksAdapter, PipAuditAdapter, SemgrepAdapter, TrivyAdapter,
    all_adapters, run_all,
)


def test_missing_binary_is_unavailable_not_clean(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    results = run_all("/tmp/x")
    assert len(results) == 5
    for r in results:
        assert r.status == "unavailable"
        assert r.findings == []


def test_argv_has_no_shell_and_target_is_single_item():
    for a in all_adapters():
        argv = a.argv("/tmp/a b; rm -rf /")
        assert argv[0] == a.name
        assert "/tmp/a b; rm -rf /" in argv


def test_bandit_parse():
    sample = {"results": [{"test_id": "B602", "filename": "a.py", "line_number": 3,
                           "issue_severity": "HIGH", "issue_confidence": "HIGH",
                           "issue_text": "shell true", "code": "x"}]}
    r = BanditAdapter().parse_output(json.dumps(sample))
    assert r.status == "ok" and r.findings[0].severity == "high" and r.findings[0].line_start == 3


def test_semgrep_parse():
    sample = {"results": [{"check_id": "r1", "path": "a.py", "start": {"line": 2}, "end": {"line": 4},
                           "extra": {"severity": "ERROR", "message": "m", "lines": "l"}}]}
    r = SemgrepAdapter().parse_output(json.dumps(sample))
    assert r.findings[0].line_end == 4 and r.findings[0].severity == "high"


def test_gitleaks_parse_redacts_secret():
    sample = [{"RuleID": "aws", "File": "a.env", "StartLine": 1, "EndLine": 1,
               "Description": "AWS key", "Secret": "AKIAABCDEFGHIJKLMNOP"}]
    r = GitleaksAdapter().parse_output(json.dumps(sample))
    assert "AKIA" not in json.dumps(r.to_dict())
    assert GitleaksAdapter().parse_output("null").status == "ok"


def test_trivy_and_pip_audit_parse():
    t = {"Results": [{"Target": "req.txt", "Vulnerabilities": [
        {"VulnerabilityID": "CVE-1", "PkgName": "p", "InstalledVersion": "1", "Severity": "CRITICAL"}]}]}
    assert TrivyAdapter().parse_output(json.dumps(t)).findings[0].severity == "critical"
    p = {"dependencies": [{"name": "p", "version": "1", "vulns": [{"id": "PYSEC-1", "fix_versions": ["2"]}]}]}
    assert PipAuditAdapter().parse_output(json.dumps(p)).findings[0].category == "PYSEC-1"


def test_bad_output_is_error():
    assert BanditAdapter().parse_output("not json").status == "error"
    assert BanditAdapter().parse_output("{}").status == "error"


def test_osv_payload_and_parse():
    assert osv.build_query("requests", "2.0.0")["package"]["ecosystem"] == "PyPI"
    fs = osv.parse_response({"vulns": [{"id": "GHSA-1", "summary": "bad"}]}, "requests", "2.0.0")
    assert fs[0].category == "GHSA-1"


def test_osv_network_failure_is_unavailable():
    def boom(*a, **k):
        raise OSError("no network")
    r = osv.query_osv("requests", "2.0.0", opener=boom)
    assert r.status == "unavailable" and r.findings == []
