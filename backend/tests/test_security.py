import pytest

from app.security import (
    DEFAULT_CORS_ORIGINS,
    get_allowed_origins,
    parse_github_repo_url,
    resolve_repo_path,
)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.com/vartika6451/Yumzo", ("vartika6451", "Yumzo")),
        ("https://github.com/vartika6451/Yumzo/", ("vartika6451", "Yumzo")),
        ("https://github.com/vartika6451/Yumzo.git", ("vartika6451", "Yumzo")),
        ("github.com/vartika6451/Yumzo", ("vartika6451", "Yumzo")),
        ("vartika6451/Yumzo", ("vartika6451", "Yumzo")),
        ("  https://github.com/a/b.c_d-e  ", ("a", "b.c_d-e")),
    ],
)
def test_parse_github_url_valid(url, expected):
    assert parse_github_repo_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "https://example.com/owner/repo",
        "https://github.com/owner",
        "https://github.com/owner/repo/extra/path",
        "https://github.com/../repo",
        "https://github.com/owner/..",
        "https://github.com/-bad/repo",
        "file:///etc/passwd",
        "owner",
    ],
)
def test_parse_github_url_invalid(url):
    with pytest.raises(ValueError):
        parse_github_repo_url(url)


def test_cors_defaults_when_unset(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    assert get_allowed_origins() == DEFAULT_CORS_ORIGINS


def test_cors_reads_env_and_strips(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://a.example/, https://b.example")
    assert get_allowed_origins() == ["https://a.example", "https://b.example"]


def test_cors_ignores_wildcard(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")
    assert get_allowed_origins() == DEFAULT_CORS_ORIGINS


def test_repo_path_none_passes_through(monkeypatch):
    monkeypatch.delenv("INVESTIGATION_ROOT_DIR", raising=False)
    assert resolve_repo_path(None) is None
    assert resolve_repo_path("  ") is None


def test_repo_path_rejected_without_root(monkeypatch, tmp_path):
    monkeypatch.delenv("INVESTIGATION_ROOT_DIR", raising=False)
    with pytest.raises(ValueError, match="disabled"):
        resolve_repo_path(str(tmp_path))


def test_repo_path_inside_root_ok(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    assert resolve_repo_path(str(project), str(tmp_path)) == str(project.resolve())
    # relative paths resolve against the root
    assert resolve_repo_path("proj", str(tmp_path)) == str(project.resolve())


def test_repo_path_traversal_rejected(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "outside").mkdir()
    with pytest.raises(ValueError, match="inside"):
        resolve_repo_path("../outside", str(root))
    with pytest.raises(ValueError, match="inside"):
        resolve_repo_path("/etc", str(root))


def test_repo_path_symlink_escape_rejected(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    with pytest.raises(ValueError, match="inside"):
        resolve_repo_path("link", str(root))


def test_repo_path_sibling_prefix_rejected(tmp_path):
    # /tmp/x/root-evil must not pass a naive startswith("/tmp/x/root") check
    root = tmp_path / "root"
    root.mkdir()
    evil = tmp_path / "root-evil"
    evil.mkdir()
    with pytest.raises(ValueError, match="inside"):
        resolve_repo_path(str(evil), str(root))


def test_repo_path_missing_dir_rejected(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        resolve_repo_path("nope", str(tmp_path))
