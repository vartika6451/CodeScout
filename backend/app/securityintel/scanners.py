"""External scanner adapters. Missing binaries yield status 'unavailable', never a clean result."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from typing import Optional

from .models import Finding, ScanResult

# Fixed argv templates. The only variable part is the scan target path, passed as one argv item.
ALLOWED_ARGV = {
    "bandit": ["bandit", "-r", "{target}", "-f", "json", "-q"],
    "semgrep": ["semgrep", "--config", "auto", "--json", "--quiet", "{target}"],
    "gitleaks": ["gitleaks", "detect", "--no-git", "--source", "{target}",
                 "--report-format", "json", "--report-path", "{report}", "--redact", "--exit-code", "0"],
    "trivy": ["trivy", "fs", "--format", "json", "--quiet", "{target}"],
    # --no-deps + --disable-pip: parse the requirements file only. Without them pip-audit builds a
    # virtualenv and pip-installs the requirements, which would run code from the scanned repo.
    "pip-audit": ["pip-audit", "-f", "json", "--no-deps", "--disable-pip",
                  "--progress-spinner", "off", "-r", "{target}"],
}

_SEV = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low", "CRITICAL": "critical",
        "ERROR": "high", "WARNING": "medium", "INFO": "info", "UNKNOWN": "info"}


def _fid(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def _sev(v) -> str:
    return _SEV.get(str(v).upper(), "medium")


class ScannerAdapter:
    name = ""
    timeout = 120

    def argv(self, target: str, report: str = "") -> list:
        return [a.replace("{target}", target).replace("{report}", report)
                for a in ALLOWED_ARGV[self.name]]

    def run_dir(self, root: str) -> ScanResult:
        """Scan a checkout directory. Adapters override this when they need other targets."""
        return self.run(root)

    def parse(self, data) -> list:
        raise NotImplementedError

    def parse_output(self, text: str) -> ScanResult:
        try:
            data = json.loads(text)
        except (ValueError, TypeError) as exc:
            return ScanResult(self.name, "error", [], f"unparseable output: {exc}")
        try:
            return ScanResult(self.name, "ok", self.parse(data))
        except (KeyError, TypeError, AttributeError) as exc:
            return ScanResult(self.name, "error", [], f"unexpected schema: {exc}")

    def run(self, target: str) -> ScanResult:
        if shutil.which(self.name) is None:
            return ScanResult(self.name, "unavailable", [], f"{self.name} binary not found")
        try:
            proc = subprocess.run(self.argv(target), capture_output=True, text=True,
                                  timeout=self.timeout, shell=False)
        except subprocess.TimeoutExpired:
            return ScanResult(self.name, "error", [], f"timed out after {self.timeout}s")
        except OSError as exc:
            return ScanResult(self.name, "unavailable", [], str(exc))
        # Tools exit non-zero when findings exist; only unparseable output is an error.
        return self.parse_output(proc.stdout)


class BanditAdapter(ScannerAdapter):
    name = "bandit"

    def parse(self, data):
        out = []
        for r in data["results"]:
            line = int(r.get("line_number", 0))
            out.append(Finding(
                id=_fid("bandit", r["test_id"], r["filename"], line),
                category=r["test_id"], severity=_sev(r.get("issue_severity")),
                file=r["filename"], line_start=line, line_end=line,
                evidence=r.get("code", "").strip() or r.get("issue_text", ""),
                confidence=str(r.get("issue_confidence", "medium")).lower(),
                source="bandit", title=r.get("issue_text", "")))
        return out


class SemgrepAdapter(ScannerAdapter):
    name = "semgrep"

    def parse(self, data):
        out = []
        for r in data["results"]:
            extra = r.get("extra", {})
            start = int(r["start"]["line"])
            end = int(r["end"]["line"])
            out.append(Finding(
                id=_fid("semgrep", r["check_id"], r["path"], start),
                category=r["check_id"], severity=_sev(extra.get("severity")),
                file=r["path"], line_start=start, line_end=end,
                evidence=extra.get("lines", "") or extra.get("message", ""),
                confidence=str(extra.get("metadata", {}).get("confidence", "medium")).lower(),
                source="semgrep", title=extra.get("message", "")))
        return out


class GitleaksAdapter(ScannerAdapter):
    name = "gitleaks"

    def run(self, target: str) -> ScanResult:
        if shutil.which(self.name) is None:
            return ScanResult(self.name, "unavailable", [], f"{self.name} binary not found")
        # Report goes to a temp file outside the checkout; secrets are redacted by --redact.
        with tempfile.TemporaryDirectory(prefix="gitleaks-") as tmp:
            report = os.path.join(tmp, "report.json")
            try:
                subprocess.run(self.argv(target, report), capture_output=True, text=True,
                               timeout=self.timeout, shell=False)
            except subprocess.TimeoutExpired:
                return ScanResult(self.name, "error", [], f"timed out after {self.timeout}s")
            except OSError as exc:
                return ScanResult(self.name, "unavailable", [], str(exc))
            try:
                with open(report, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError as exc:
                return ScanResult(self.name, "error", [], f"no report produced: {exc}")
        return self.parse_output(text)

    def parse(self, data):
        out = []
        for r in data or []:
            start = int(r["StartLine"])
            # Never echo the secret value itself.
            out.append(Finding(
                id=_fid("gitleaks", r["RuleID"], r["File"], start),
                category=f"secret:{r['RuleID']}", severity="high",
                file=r["File"], line_start=start, line_end=int(r.get("EndLine", start)),
                evidence=f"{r.get('Description', 'secret')} (value redacted)",
                confidence="high", source="gitleaks", title=r.get("Description", "")))
        return out


class TrivyAdapter(ScannerAdapter):
    name = "trivy"

    def parse(self, data):
        out = []
        for res in data.get("Results") or []:
            target = res.get("Target", "")
            for v in res.get("Vulnerabilities") or []:
                out.append(Finding(
                    id=_fid("trivy", v["VulnerabilityID"], target, v.get("PkgName")),
                    category=v["VulnerabilityID"], severity=_sev(v.get("Severity")),
                    file=target, line_start=0, line_end=0,
                    evidence=f"{v.get('PkgName')} {v.get('InstalledVersion')} fixed in {v.get('FixedVersion', 'n/a')}",
                    confidence="high", source="trivy", title=v.get("Title", "")))
        return out


def find_requirements(root: str) -> list:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")]
        for fn in filenames:
            if fn.startswith("requirements") and fn.endswith(".txt"):
                path = os.path.join(dirpath, fn)
                if not os.path.islink(path):
                    found.append(path)
    return sorted(found)


def unsafe_requirement_lines(path: str) -> list:
    """Requirement lines that pip would have to install or fetch to resolve (never audited)."""
    bad = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.split(" #", 1)[0].strip()
                if not line or line.startswith("#"):
                    continue
                low = line.lower()
                if (low.startswith(("-e", "--editable", "-r", "--requirement", "-c", "--constraint", "."))
                        or "://" in low or " @ " in low or low.startswith(("/", "~"))
                        or "git+" in low):
                    bad.append(line[:120])
    except OSError as exc:
        bad.append(f"unreadable: {exc}")
    return bad


class PipAuditAdapter(ScannerAdapter):
    name = "pip-audit"

    def run_dir(self, root: str) -> ScanResult:
        """pip-audit needs a requirements file, so run it once per requirements*.txt."""
        files = find_requirements(root)
        if not files:
            return ScanResult(self.name, "unavailable", [],
                              "not applicable: no requirements*.txt found in checkout")
        findings, details = [], []
        for path in files:
            bad = unsafe_requirement_lines(path)
            if bad:
                return ScanResult(self.name, "error", [],
                                  f"{os.path.relpath(path, root)}: not audited, unsupported without installing "
                                  f"(editable, local path, URL or include): {bad[0]}")
            res = self.run(path)
            if res.status != "ok":
                return ScanResult(self.name, res.status, [], f"{os.path.relpath(path, root)}: {res.detail}")
            for f in res.findings:
                f.file = os.path.relpath(path, root)
            findings.extend(res.findings)
        return ScanResult(self.name, "ok", findings, f"audited {len(files)} requirements file(s)")

    def run(self, target: str) -> ScanResult:
        if shutil.which(self.name) is None:
            return ScanResult(self.name, "unavailable", [], f"{self.name} binary not found")
        try:
            proc = subprocess.run(self.argv(target), capture_output=True, text=True,
                                  timeout=self.timeout, shell=False)
        except subprocess.TimeoutExpired:
            return ScanResult(self.name, "error", [], f"timed out after {self.timeout}s")
        except OSError as exc:
            return ScanResult(self.name, "unavailable", [], str(exc))
        if not proc.stdout.strip():
            # e.g. unpinned requirements under --no-deps: pip-audit exits non-zero with no JSON.
            return ScanResult(self.name, "error", [],
                              f"pip-audit exit {proc.returncode} without output: {proc.stderr.strip()[:300]}")
        return self.parse_output(proc.stdout)

    def parse(self, data):
        out = []
        deps = data["dependencies"] if isinstance(data, dict) else data
        for d in deps:
            for v in d.get("vulns", []):
                out.append(Finding(
                    id=_fid("pip-audit", v["id"], d["name"]),
                    category=v["id"], severity="high",
                    file="requirements.txt", line_start=0, line_end=0,
                    evidence=f"{d['name']} {d.get('version')} fixed in {','.join(v.get('fix_versions', [])) or 'n/a'}",
                    confidence="high", source="pip-audit", title=v.get("description", "")))
        return out


def all_adapters() -> list:
    return [BanditAdapter(), SemgrepAdapter(), GitleaksAdapter(), TrivyAdapter(), PipAuditAdapter()]


def run_all(target: str, adapters: Optional[list] = None) -> list:
    return [a.run(target) for a in (adapters or all_adapters())]
