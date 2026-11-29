"""Pure, dependency-free entry point used by the API route.

Takes {repo-relative path: file content} and returns the report dict. Nothing here
executes repository code: Python files are parsed with ast only, and external
scanner binaries are never invoked (there is no checkout on disk to point them at).
"""
from __future__ import annotations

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
