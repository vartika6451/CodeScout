"""FastAPI glue: current-user dependency and repository access check."""

from typing import Any, Dict

from fastapi import HTTPException, Request

from app.auth.csrf import CsrfError
from app.auth.service import authenticate, enforce_csrf, runtime
from app.auth.sessions import SESSION_COOKIE


def client_ip(request: Request):
    return request.client.host if request.client else None


def get_current_user(request: Request) -> Dict[str, Any]:
    config = runtime.config
    try:
        enforce_csrf(config, request.method, request.headers)
    except CsrfError:
        runtime.store.record_audit(
            "csrf_denied", detail={"path": request.url.path}, ip=client_ip(request)
        )
        raise HTTPException(status_code=403, detail="Request rejected")

    user = authenticate(runtime.store, config, request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_repository(user: Dict[str, Any], repository: str, request: Request) -> None:
    """404 (never 403) when the user has not indexed the repository."""
    from app.rag.vector_store import user_has_repository

    if not user_has_repository(user["id"], repository):
        runtime.store.record_audit(
            "access_denied",
            user_id=user["id"],
            repository=repository,
            detail={"path": request.url.path},
            ip=client_ip(request),
        )
        raise HTTPException(status_code=404, detail="Repository not found")
