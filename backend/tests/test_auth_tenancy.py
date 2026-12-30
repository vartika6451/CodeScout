import pytest

from app.auth import tenancy
from app.auth.service import authenticate
from app.auth.config import load_config

A, B = 1, 2


class MemDB:
    """Interprets tenancy Query objects against in-memory rows."""

    def __init__(self):
        self.rows = []  # dicts

    def run(self, q):
        if q.kind == "insert":
            uid, repo, fp, content, idx, _ = q.params
            self.rows.append(dict(user_id=uid, repository=repo, file_path=fp, content=content))
        elif q.kind == "delete":
            uid, repo = q.params
            before = len(self.rows)
            self.rows = [r for r in self.rows if not (r["user_id"] == uid and r["repository"] == repo)]
            return before - len(self.rows)
        elif q.kind == "search":
            _, uid, repo, _, _ = q.params
            return [r for r in self.rows if r["user_id"] == uid and r["repository"] == repo]
        elif q.kind == "exists":
            uid, repo = q.params
            return any(r["user_id"] == uid and r["repository"] == repo for r in self.rows)
        elif q.kind == "list":
            (uid,) = q.params
            return sorted({r["repository"] for r in self.rows if r["user_id"] == uid})


def seed():
    db = MemDB()
    db.run(tenancy.insert_chunk(A, "o/r", "a.py", "A secret", 0, [0.1]))
    db.run(tenancy.insert_chunk(B, "o/r", "a.py", "B code", 0, [0.1]))
    db.rows.append(dict(user_id=None, repository="o/r", file_path="l.py", content="legacy"))
    return db


def test_user_cannot_read_other_users_rows():
    db = seed()
    got = db.run(tenancy.search_similar(B, "o/r", [0.1], 5))
    assert [r["content"] for r in got] == ["B code"]


def test_user_cannot_delete_other_users_rows():
    db = seed()
    assert db.run(tenancy.delete_repository(B, "o/r")) == 1
    assert [r["content"] for r in db.rows if r["user_id"] == A] == ["A secret"]
    assert any(r["user_id"] is None for r in db.rows)


def test_legacy_null_rows_invisible_to_everyone():
    db = seed()
    for uid in (A, B):
        assert all(r["content"] != "legacy" for r in db.run(tenancy.search_similar(uid, "o/r", [0.1], 5)))
    db.rows = [r for r in db.rows if r["user_id"] is None]
    assert not db.run(tenancy.repository_exists(A, "o/r"))
    assert db.run(tenancy.list_repositories(A)) == []


def test_exists_and_list_scoped():
    db = seed()
    assert db.run(tenancy.repository_exists(A, "o/r"))
    assert not db.run(tenancy.repository_exists(A, "o/other"))
    assert db.run(tenancy.list_repositories(B)) == ["o/r"]


@pytest.mark.parametrize("bad", [None, 0, -1, "1", True])
def test_user_id_required_and_validated(bad):
    with pytest.raises(ValueError):
        tenancy.delete_repository(bad, "o/r")
    with pytest.raises(ValueError):
        tenancy.search_similar(bad, "o/r", [0.1], 1)
    with pytest.raises(ValueError):
        tenancy.list_repositories(bad)


def test_builders_require_positional_user_id():
    with pytest.raises(TypeError):
        tenancy.delete_repository("o/r")  # type: ignore[call-arg]


def test_every_builder_filters_or_sets_user_id():
    qs = [
        tenancy.insert_chunk(A, "o/r", "f", "c", 0, [0.1]),
        tenancy.delete_repository(A, "o/r"),
        tenancy.search_similar(A, "o/r", [0.1], 5),
        tenancy.list_repositories(A),
        tenancy.repository_exists(A, "o/r"),
        tenancy.load_files(A, "o/r"),
    ]
    for q in qs:
        assert "user_id" in q.sql and A in q.params
        if q.kind != "insert":
            assert "user_id = %s" in q.sql


def test_app_sql_on_code_chunks_only_in_tenancy_module():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    offenders = []
    for p in root.rglob("*.py"):
        if p.name == "tenancy.py":
            continue
        text = p.read_text()
        if "FROM code_chunks" in text or "INTO code_chunks" in text:
            offenders.append(str(p))
    assert offenders == []


class StubStore:
    def __init__(self):
        self.calls = []

    def upsert_user(self, *a):
        self.calls.append("upsert")
        return {"id": 9, "login": a[1], "name": None, "avatar_url": None}

    def get_session_user(self, h, now):
        self.calls.append(h)
        return None


def test_authenticate_requires_cookie_unless_dev_mode():
    store = StubStore()
    cfg = load_config({})
    assert authenticate(store, cfg, None) is None
    assert authenticate(store, cfg, "rawid") is None
    assert "rawid" not in store.calls  # hashed before lookup
    dev = load_config({"AUTH_DISABLED": "true", "APP_ENV": "development"})
    assert authenticate(store, dev, None)["login"] == "dev-local"
