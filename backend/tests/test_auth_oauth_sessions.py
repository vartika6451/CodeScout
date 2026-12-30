from datetime import datetime, timedelta, timezone

import pytest

from app.auth import oauth, sessions
from app.auth.repository import AuthStore

NOW = datetime(2025, 1, 1, tzinfo=timezone.utc)


class MemStateStore:
    def __init__(self):
        self.rows = {}

    def save(self, h, verifier, expires_at):
        self.rows[h] = oauth.StateRecord(verifier, expires_at)

    def pop(self, h):
        return self.rows.pop(h, None)


def test_pkce_rfc7636_vector():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert oauth.code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_verifier_length_in_rfc_range():
    assert 43 <= len(oauth.generate_code_verifier()) <= 128


def test_state_roundtrip_and_hash_only_stored():
    store = MemStateStore()
    start = oauth.begin_authorization(store, NOW)
    assert start.state not in store.rows  # only the hash is stored
    verifier = oauth.complete_authorization(store, start.state, start.state, NOW)
    assert oauth.code_challenge(verifier) == start.code_challenge


def test_state_replay_rejected():
    store = MemStateStore()
    s = oauth.begin_authorization(store, NOW)
    oauth.complete_authorization(store, s.state, s.state, NOW)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, s.state, s.state, NOW)


def test_state_mismatch_with_cookie_rejected_and_burned():
    store = MemStateStore()
    s = oauth.begin_authorization(store, NOW)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, s.state, "other", NOW)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, s.state, s.state, NOW)


def test_state_expired_rejected():
    store = MemStateStore()
    s = oauth.begin_authorization(store, NOW, ttl_seconds=60)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, s.state, s.state, NOW + timedelta(seconds=61))


def test_unknown_or_missing_state_rejected():
    store = MemStateStore()
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, "x", "x", NOW)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, None, "x", NOW)
    with pytest.raises(oauth.OAuthStateError):
        oauth.complete_authorization(store, "x", None, NOW)


def test_session_id_entropy_and_hash():
    a, b = sessions.new_session_id(), sessions.new_session_id()
    assert a != b and len(a) >= 43  # >= 256 bits base64url
    h = sessions.hash_session_id(a)
    assert h != a and len(h) == 64


def test_session_active_expired_revoked():
    future, past = NOW + timedelta(hours=1), NOW - timedelta(hours=1)
    assert sessions.is_session_active(future, None, NOW)
    assert not sessions.is_session_active(past, None, NOW)
    assert not sessions.is_session_active(future, NOW, NOW)


def test_cookie_attributes():
    kw = sessions.cookie_kwargs("n", "v", 100, True)
    assert kw["httponly"] is True and kw["secure"] is True
    assert kw["samesite"] == "lax" and kw["path"] == "/"


class FakeCursor:
    def __init__(self, log, rows):
        self.log, self.rows = log, rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params):
        self.log.append((sql, params))

    def fetchone(self):
        return self.rows


class FakeConn:
    def __init__(self, log, rows=None):
        self.log, self.rows = log, rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return FakeCursor(self.log, self.rows)

    def commit(self):
        pass


def test_store_persists_hash_not_raw_session_id():
    log = []
    store = AuthStore(lambda: FakeConn(log))
    sid = sessions.new_session_id()
    store.create_session(1, sessions.hash_session_id(sid), NOW)
    assert all(sid not in str(p) for _, p in log)
    assert sessions.hash_session_id(sid) in log[0][1]


def test_session_lookup_sql_enforces_expiry_and_revocation():
    log = []
    store = AuthStore(lambda: FakeConn(log, rows=None))
    assert store.get_session_user("h", NOW) is None
    sql = log[0][0]
    assert "revoked_at IS NULL" in sql and "expires_at > %s" in sql


def test_audit_detail_is_redacted():
    log = []
    store = AuthStore(lambda: FakeConn(log))
    store.record_audit("login", user_id=1, detail={"note": "token=ghp_" + "a" * 30})
    assert "ghp_" not in log[0][1][3]
