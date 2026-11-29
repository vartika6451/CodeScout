from __future__ import annotations

from .models import ScanResult
from .risk import predict_risks, score_findings

DISCLAIMER = ("This score reflects only the checks that ran. A low score is not proof of safety. "
              "Unavailable scanners and unchecked areas are not counted as clean.")


def build_report(rule_findings: list, scan_results: list, files: list = None,
                 test_files: list = None, new_endpoints: list = None) -> dict:
    findings = list(rule_findings)
    for r in scan_results:
        findings.extend(r.findings)
    ran = [r.scanner for r in scan_results if r.status == "ok"]
    unavailable = [r.scanner for r in scan_results if r.status == "unavailable"]
    errored = [r.scanner for r in scan_results if r.status == "error"]
    risks = predict_risks(rule_findings, files or [], test_files or [], new_endpoints)
    score = score_findings(findings)
    total = len(ran) + len(unavailable) + len(errored)
    return {
        "findings": [f.to_dict() for f in findings],
        "predictions": [r.to_dict() for r in risks],
        "score": score,
        "coverage": {
            "builtin_rules": "ran",
            "scanners_ran": ran, "scanners_unavailable": unavailable, "scanners_errored": errored,
            "external_scanners_run": f"{len(ran)} of {total}",
            "explanation": (f"Built-in rules ran. External scanners that ran: {ran or 'none'}. "
                            f"Unavailable: {unavailable or 'none'}. Errors: {errored or 'none'}."),
        },
        "disclaimer": DISCLAIMER,
    }
