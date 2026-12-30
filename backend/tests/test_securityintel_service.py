from pathlib import Path

from app.securityintel.service import reassemble_chunks, scan_files

ROOT = Path(__file__).parent / "fixtures" / "vulnerable_repo"


def _fixture_files() -> dict:
    return {
        p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8")
        for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    }


def _split(text: str, size: int = 400, overlap: int = 100) -> list:
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        if i + size >= len(text):
            break
        i += size - overlap
    return out


def test_scan_files_finds_planted_vulns_and_labels_coverage():
    report = scan_files(_fixture_files())
    cats = {(f["category"], f["file"]) for f in report["findings"]}
    assert ("hardcoded-secret", "app/main.py") in cats
    assert ("dockerfile-root", "Dockerfile") in cats
    assert len(report["findings"]) == 8
    assert report["files_scanned"] == 3
    assert report["coverage"]["scanners_ran"] == []
    assert len(report["coverage"]["scanners_unavailable"]) == 5
    assert report["disclaimer"]
    assert all(p["kind"] == "prediction" for p in report["predictions"])


def test_scan_files_clean_input_has_no_findings():
    report = scan_files({"app/ok.py": "def add(a, b):\n    return a + b\n"})
    assert report["findings"] == []


def test_reassemble_removes_overlap_and_still_detects_vulns():
    original = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    chunks = _split(original)
    assert len(chunks) > 1
    assert reassemble_chunks(chunks) == original
    report = scan_files({"app/main.py": reassemble_chunks(chunks)}, approximate_lines=True)
    assert report["line_numbers_approximate"] is True
    assert any(f["category"] == "eval-exec" for f in report["findings"])


def test_reassemble_without_overlap_inserts_newline():
    assert reassemble_chunks(["abc", "xyz"]) == "abc\nxyz"
