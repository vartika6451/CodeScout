"""Environment parsing for auth, including the dev-mode no-auth guard."""

import os
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple


class AuthConfigError(RuntimeError):
    """Raised when auth configuration is unsafe or invalid."""


DEFAULT_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
)

DEV_USER = {
    "github_id": 0,
    "login": "dev-local",
    "name": "Local Developer",
    "avatar_url": None,
}


def _truthy(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _int_env(env: Mapping[str, str], name: str, default: int) -> int:
    try:
        value = int(env.get(name) or default)
    except ValueError as exc:
        raise AuthConfigError(f"{name} must be an integer") from exc
    if value <= 0:
        raise AuthConfigError(f"{name} must be positive")
    return value


@dataclass(frozen=True)
class AuthConfig:
    app_env: str
    auth_disabled: bool
    github_client_id: str
    github_client_secret: str = ""
    oauth_redirect_uri: str = ""
    frontend_url: str = "http://localhost:3000"
    session_ttl_seconds: int = 60 * 60 * 24 * 7
    cookie_secure: bool = True
    allowed_origins: Tuple[str, ...] = DEFAULT_ORIGINS
    token_encryption_key: str = ""
    workspace_root: str = ""
    login_rate_limit: int = 20

    def __repr__(self) -> str:  # never print secrets
        return (
            f"AuthConfig(app_env={self.app_env!r}, "
            f"auth_disabled={self.auth_disabled!r}, secrets=<redacted>)"
        )


def load_config(env: Optional[Mapping[str, str]] = None) -> AuthConfig:
    env = os.environ if env is None else env

    app_env = (env.get("APP_ENV") or "production").strip().lower()
    auth_disabled = _truthy(env.get("AUTH_DISABLED"))

    if auth_disabled and app_env != "development":
        raise AuthConfigError(
            "AUTH_DISABLED=true is only allowed when APP_ENV=development"
        )

    origins_raw = env.get("CORS_ALLOWED_ORIGINS")
    if origins_raw:
        origins = tuple(
            o.strip().rstrip("/") for o in origins_raw.split(",") if o.strip()
        )
    else:
        origins = DEFAULT_ORIGINS
    if "*" in origins:
        raise AuthConfigError(
            "CORS_ALLOWED_ORIGINS must list explicit origins, not '*'"
        )

    secure_raw = env.get("COOKIE_SECURE")
    cookie_secure = (
        _truthy(secure_raw) if secure_raw is not None else app_env != "development"
    )

    try:
        ttl = int(env.get("SESSION_TTL_SECONDS") or 60 * 60 * 24 * 7)
    except ValueError as exc:
        raise AuthConfigError("SESSION_TTL_SECONDS must be an integer") from exc
    if ttl <= 0:
        raise AuthConfigError("SESSION_TTL_SECONDS must be positive")

    return AuthConfig(
        app_env=app_env,
        auth_disabled=auth_disabled,
        github_client_id=env.get("GITHUB_OAUTH_CLIENT_ID", ""),
        github_client_secret=env.get("GITHUB_OAUTH_CLIENT_SECRET", ""),
        oauth_redirect_uri=env.get("OAUTH_REDIRECT_URI", ""),
        frontend_url=(env.get("FRONTEND_URL") or "http://localhost:3000"),
        session_ttl_seconds=ttl,
        cookie_secure=cookie_secure,
        allowed_origins=origins,
        token_encryption_key=env.get("TOKEN_ENCRYPTION_KEY", ""),
        workspace_root=env.get("REPO_WORKSPACE_ROOT", ""),
        login_rate_limit=_int_env(env, "LOGIN_RATE_LIMIT_PER_MINUTE", 20),
    )
