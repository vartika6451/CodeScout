"""OSV.dev query helpers. The network call is isolated in query_osv."""
from __future__ import annotations

import json
import urllib.request

from .models import Finding, ScanResult

OSV_URL = "https://api.osv.dev/v1/query"


def build_query(name: str, version: str, ecosystem: str = "PyPI") -> dict:
    return {"package": {"name": name, "ecosystem": ecosystem}, "version": version}


def parse_response(payload: dict, name: str, version: str) -> list:
    out = []
    for v in payload.get("vulns", []) or []:
        raw = v.get("database_specific", {}).get("severity")
        sev = raw.lower() if isinstance(raw, str) else "medium"
        out.append(Finding(
            id=f"osv:{v['id']}:{name}", category=v["id"], severity=sev,
            file="dependencies", line_start=0, line_end=0,
            evidence=f"{name} {version}: {v.get('summary', '')}",
            confidence="high", source="osv", title=v.get("summary", "")))
    return out


def query_osv(name: str, version: str, ecosystem: str = "PyPI", timeout: float = 10.0,
              opener=urllib.request.urlopen) -> ScanResult:
    """Return unavailable on any network or parse failure, never an empty clean result."""
    body = json.dumps(build_query(name, version, ecosystem)).encode()
    req = urllib.request.Request(OSV_URL, data=body, headers={"Content-Type": "application/json"})
    try:
        with opener(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode())
    except Exception as exc:  # network, TLS, JSON: all mean we could not check
        return ScanResult("osv", "unavailable", [], f"{type(exc).__name__}: {exc}")
    return ScanResult("osv", "ok", parse_response(payload, name, version))
