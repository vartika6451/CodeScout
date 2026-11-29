"""Session id handling. Only the sha256 hash of an id is ever stored."""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

SESSION_COOKIE = "codescout_session"
OAUTH_STATE_COOKIE = "codescout_oauth_state"


def new_session_id() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_session_id(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


def session_expiry(now: datetime, ttl_seconds: int) -> datetime:
    return now + timedelta(seconds=ttl_seconds)


def is_session_active(
    expires_at: datetime, revoked_at: Optional[datetime], now: datetime
) -> bool:
    return revoked_at is None and expires_at > now


def cookie_kwargs(
    name: str, value: str, max_age: int, secure: bool
) -> Dict[str, Any]:
    """Keyword arguments for Starlette's response.set_cookie."""
    return {
        "key": name,
        "value": value,
        "max_age": max_age,
        "path": "/",
        "httponly": True,
        "secure": secure,
        "samesite": "lax",
    }
