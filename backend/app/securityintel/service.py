"""Pure, dependency-free entry point used by the API route.

Takes {repo-relative path: file content} and returns the report dict. Nothing here
executes repository code: Python files are parsed with ast only, and external
scanner binaries are never invoked (there is no checkout on disk to point them at).
"""
from __future__ import annotations

import os

from .checkout import MAX_FILE_BYTES, SKIP_DIRS
from .models import ScanResult
from .report import build_report
from .rules import scan_file
from .scanners import all_adapters

MAX_CHUNK_OVERLAP = 200  # matches chunk_overlap in app/rag/chunker.py


def reassemble_chunks(chunks: list, max_overlap: int = MAX_CHUNK_OVERLAP) -> str:
    """Join ordered chunk strings, removing the overlap between consecutive chunks.

    Best effort: the splitter strips whitespace at chunk edges, so the result can differ
    slightly from the original file and line numbers are approximate.
    """
    out = ""
    for chunk in chunks:
        if not out:
            out = chunk
            continue
        n = 0
        for k in range(min(len(out), len(chunk), max_overlap), 0, -1):
            if out.endswith(chunk[:k]):
                n = k
                break
        out += chunk[n:] if n else "\n" + chunk
    return out


def _is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return "/tests/" in "/" + path or name.startswith("test_") or name.endswith("_test.py")


def scan_files(files: dict, approximate_lines: bool = False) -> dict:
    """Run built-in rules over {path: content} and return the full report."""
    rule_findings = []
    for path in sorted(files):
        rule_findings.extend(scan_file(path, files[path], path))
    scan_results = [
        ScanResult(a.name, "unavailable",
                   detail="external scanners are not run for indexed repositories (no checkout on disk)")
        for a in all_adapters()
    ]
    paths = sorted(files)
    report = build_report(rule_findings, scan_results, files=paths,
                          test_files=[p for p in paths if _is_test(p)])
    report["files_scanned"] = len(paths)
    report["source"] = "indexed-chunks" if approximate_lines else "files"
    report["line_numbers_approximate"] = approximate_lines
    return report


def read_checkout_files(root: str) -> dict:
    """Read text files from a checkout. Skips .git, symlinks, binaries and oversize files."""
    files = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not os.path.islink(os.path.join(dirpath, d)))
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            try:
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    continue
                with open(path, "rb") as fh:
                    raw = fh.read()
            except OSError:
                continue
            if b"\0" in raw:
                continue
            files[os.path.relpath(path, root).replace(os.sep, "/")] = raw.decode("utf-8", errors="replace")
    return files


def _relativize(result: ScanResult, root: str) -> ScanResult:
    prefix = os.path.realpath(root).rstrip(os.sep) + os.sep
    for f in result.findings:
        for candidate in (prefix, root.rstrip(os.sep) + os.sep):
            if f.file.startswith(candidate):
                f.file = f.file[len(candidate):]
                break
    return result


def scan_checkout(root: str, adapters: list = None) -> dict:
    """Scan a real directory: built-in rules plus every external scanner with its real status.

    Repository code is never executed. A scanner that is missing, not applicable or fails is
    reported as such, never as clean.
    """
    files = read_checkout_files(root)
    rule_findings = []
    for path in sorted(files):
        rule_findings.extend(scan_file(path, files[path], path))
    scan_results = [_relativize(a.run_dir(root), root) for a in (adapters or all_adapters())]
    paths = sorted(files)
    report = build_report(rule_findings, scan_results, files=paths,
                          test_files=[p for p in paths if _is_test(p)])
    report["files_scanned"] = len(paths)
    report["source"] = "checkout"
    report["line_numbers_approximate"] = False
    report["scanners"] = [{"scanner": r.scanner, "status": r.status, "detail": r.detail,
                           "findings": len(r.findings)} for r in scan_results]
    return report
