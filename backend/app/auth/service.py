"""Dependency-free request authentication and runtime wiring."""

import threading
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional

from app.auth.config import DEV_USER, AuthConfig, load_config
from app.auth.crypto import TokenCipher, build_cipher
from app.auth.csrf import check_csrf
from app.auth.repository import AuthStore
from app.auth.sessions import hash_session_id


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def authenticate(
    store: AuthStore,
    config: AuthConfig,
    session_cookie: Optional[str],
    now: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve the current user, or None when unauthenticated."""
    now = now or utcnow()
    if config.auth_disabled:
        # load_config guarantees APP_ENV=development here
        return store.upsert_user(
            DEV_USER["github_id"], DEV_USER["login"], DEV_USER["name"], None, None
        )
    if not session_cookie:
        return None
    return store.get_session_user(hash_session_id(session_cookie), now)


def enforce_csrf(config: AuthConfig, method: str, headers: Mapping[str, str]) -> None:
    if config.auth_disabled:
        return
    check_csrf(method, headers, config.allowed_origins)


class Runtime:
    """Lazily built config, store and cipher shared by the app."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._config: Optional[AuthConfig] = None
        self._store: Optional[AuthStore] = None
        self._cipher: Optional[TokenCipher] = None

    @property
    def config(self) -> AuthConfig:
        with self._lock:
            if self._config is None:
                self._config = load_config()
            return self._config

    @property
    def store(self) -> AuthStore:
        with self._lock:
            if self._store is None:
                from app.services.database import get_connection  # lazy: needs DATABASE_URL

                self._store = AuthStore(get_connection)
            return self._store

    @property
    def cipher(self) -> TokenCipher:
        if self._cipher is None:
            self._cipher = build_cipher(self.config.token_encryption_key)
        return self._cipher


runtime = Runtime()
