"""Seams between features that were built on separate branches.

Needs no database or network: every request here is rejected, or stubbed,
before it would reach one.
"""

import os

os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")

from fastapi.testclient import TestClient

from app.auth.deps import get_current_user
from app.auth.service import runtime
from app.main import app
from app.routes import security

ORIGIN = runtime.config.allowed_origins[0]
CSRF = {"Origin": ORIGIN, "X-Requested-With": "CodeScout"}

# Reachable without a session, on purpose.
PUBLIC_PATHS = {"/health", "/auth/github/login", "/auth/github/callback"}


def test_cors_preflight_allows_the_csrf_header():
    response = TestClient(app).options(
        "/analyze",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-requested-with",
        },
    )
    assert response.status_code == 200, response.text


def test_every_non_public_route_requires_a_session():
    client = TestClient(app)
    # The OpenAPI schema lists routes from included routers; app.routes may not.
    paths = app.openapi()["paths"]
    assert {"/analyze", "/chat", "/investigate", "/security/{owner}/{repo}"} <= set(paths)
    unprotected = []
    for path, operations in paths.items():
        if path in PUBLIC_PATHS:
            continue
        url = path.replace("{owner}", "o").replace("{repo}", "r")
        for method in operations:
            status = client.request(method.upper(), url, headers=CSRF).status_code
            if status != 401:
                unprotected.append((method.upper(), path, status))
    assert unprotected == []


def test_security_scan_is_limited_to_the_callers_repositories(monkeypatch):
    seen = {}

    def fake_require_repository(user, repository, request):
        seen["checked"] = (user["id"], repository)

    def fake_load(user_id, repository):
        seen["loaded"] = (user_id, repository)
        return {"a.py": "x = 1\n"}

    monkeypatch.setattr(security, "require_repository", fake_require_repository)
    monkeypatch.setattr(security, "load_indexed_files", fake_load)
    app.dependency_overrides[get_current_user] = lambda: {"id": 7}
    try:
        response = TestClient(app).get("/security/o/r")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200, response.text
    assert seen == {"checked": (7, "o/r"), "loaded": (7, "o/r")}
