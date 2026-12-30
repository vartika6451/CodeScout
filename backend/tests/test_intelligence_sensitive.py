import pytest

from app.intelligence.limits import check_file_size, check_repo_size
from app.intelligence.sensitive import find_secret_patterns, is_sensitive_path
from app.services.file_filter import should_analyze_file


@pytest.mark.parametrize(
    "path",
    [".env", ".env.local", "backend/.env.production", "certs/server.pem", "id_rsa",
     "home/.ssh/config", "deploy/credentials.json", "tls/private.key", "config/secrets.py"],
)
def test_sensitive_paths(path):
    assert is_sensitive_path(path)


@pytest.mark.parametrize(
    "path", ["backend/.env.example", "app/main.py", "src/keyboard.ts", "README.md", ""]
)
def test_non_sensitive_paths(path):
    assert not is_sensitive_path(path)


def test_content_patterns():
    assert "aws_access_key" in find_secret_patterns("k = 'AKIAIOSFODNN7EXAMPLE'")
    assert "private_key" in find_secret_patterns("-----BEGIN RSA PRIVATE KEY-----\nabc")
    assert "generic_secret_assignment" in find_secret_patterns('api_key = "abcd1234efgh5678ijkl"')
    assert find_secret_patterns("def add(a, b):\n    return a + b\n") == []


def test_file_filter_blocks_sensitive_but_keeps_existing_behaviour():
    assert should_analyze_file("app/main.py")
    assert not should_analyze_file("config/secrets.py")
    assert not should_analyze_file("node_modules/x/index.js")
    assert not should_analyze_file("poetry.lock")
    assert not should_analyze_file("notes.txt")


def test_limits():
    assert check_file_size(10).allowed
    assert not check_file_size(2_000_000).allowed
    assert not check_file_size(-1).allowed
    assert check_repo_size(1000, 10).allowed
    assert not check_repo_size(1000, 10_000).allowed
    assert not check_repo_size(10**12, 1).allowed
