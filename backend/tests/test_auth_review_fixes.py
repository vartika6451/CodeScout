import os

import pytest

from app.auth import repository
from app.auth.config import AuthConfigError, load_config
from app.auth.paths import RepoPathError, resolve_user_repo_path
from app.auth.ratelimit import RateLimiter
from datetime import datetime, timezone


def test_repo_path_none_or_blank_passes_through(tmp_path):
    assert resolve_user_repo_path(str(tmp_path), 1, None) is None
    assert resolve_user_repo_path("", 1, "  ") is None


def test_repo_path_disabled_without_root():
    with pytest.raises(RepoPathError):
        resolve_user_repo_path("", 1, "repo")


def test_repo_path_inside_user_root(tmp_path):
    out = resolve_user_repo_path(str(tmp_path), 7, "proj/src")
    assert out == str((tmp_path / "7" / "proj" / "src").resolve())


@pytest.mark.parametrize("bad", ["/etc", "../2/repo", "a/../../2", "..", "x\0y"])
def test_repo_path_escapes_rejected(tmp_path, bad):
    with pytest.raises(RepoPathError):
        resolve_user_repo_path(str(tmp_path), 1, bad)


def test_repo_path_other_users_dir_rejected(tmp_path):
    other = tmp_path / "2" / "repo"
    other.mkdir(parents=True)
    with pytest.raises(RepoPathError):
        resolve_user_repo_path(str(tmp_path), 1, str(other))


def test_repo_path_symlink_escape_rejected(tmp_path):
    (tmp_path / "1").mkdir()
    (tmp_path / "secret").mkdir()
    os.symlink(tmp_path / "secret", tmp_path / "1" / "link")
    with pytest.raises(RepoPathError):
        resolve_user_repo_path(str(tmp_path), 1, "link")


def test_rate_limiter_window():
    t = [0.0]
    rl = RateLimiter(2, 60, clock=lambda: t[0])
    assert rl.allow("a") and rl.allow("a")
    assert not rl.allow("a")
    assert rl.allow("b")
    t[0] = 61
    assert rl.allow("a")


class FakeConn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return self

    def execute(self, sql, params):
        self.log.append((sql, params))

    def commit(self):
        pass


def test_purge_expired_runs_scoped_deletes():
    log = []
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    repository.AuthStore(lambda: FakeConn(log)).purge_expired(now)
    assert log == [
        (repository.PURGE_OAUTH_STATES_SQL, (now,)),
        (repository.PURGE_SESSIONS_SQL, (now,)),
    ]
    assert "expires_at <= %s" in repository.PURGE_OAUTH_STATES_SQL
    assert "revoked_at IS NOT NULL" in repository.PURGE_SESSIONS_SQL


def test_config_workspace_and_rate_limit():
    cfg = load_config({"REPO_WORKSPACE_ROOT": "/w", "LOGIN_RATE_LIMIT_PER_MINUTE": "5"})
    assert cfg.workspace_root == "/w" and cfg.login_rate_limit == 5
    assert load_config({}).workspace_root == ""
    with pytest.raises(AuthConfigError):
        load_config({"LOGIN_RATE_LIMIT_PER_MINUTE": "0"})
    with pytest.raises(AuthConfigError):
        load_config({"LOGIN_RATE_LIMIT_PER_MINUTE": "x"})
