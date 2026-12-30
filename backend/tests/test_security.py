import pytest

from app.security import parse_github_repo_url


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
