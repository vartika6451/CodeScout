"""OAuth state and PKCE (RFC 7636) helpers. Stdlib only."""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Protocol

STATE_TTL_SECONDS = 600


class OAuthStateError(Exception):
    """State is missing, mismatched, expired or already used."""


@dataclass(frozen=True)
class StateRecord:
    code_verifier: str
    expires_at: datetime


class StateStore(Protocol):
    def save(self, state_hash: str, code_verifier: str, expires_at: datetime) -> None: ...

    def pop(self, state_hash: str) -> Optional[StateRecord]:
        """Atomically fetch and delete (single use)."""
        ...


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def generate_code_verifier() -> str:
    # 64 random bytes -> 86 url-safe chars, within the 43..128 RFC range
    return secrets.token_urlsafe(64)


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def hash_state(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuthorizationStart:
    state: str
    code_challenge: str


def begin_authorization(
    store: StateStore, now: datetime, ttl_seconds: int = STATE_TTL_SECONDS
) -> AuthorizationStart:
    state = generate_state()
    verifier = generate_code_verifier()
    store.save(hash_state(state), verifier, now + timedelta(seconds=ttl_seconds))
    return AuthorizationStart(state=state, code_challenge=code_challenge(verifier))


def complete_authorization(
    store: StateStore,
    query_state: Optional[str],
    cookie_state: Optional[str],
    now: datetime,
) -> str:
    """Validate the callback state and return the PKCE code_verifier.

    The state must match the browser-bound cookie (blocks login CSRF), exist
    server side, be unexpired, and is consumed on first use.
    """
    if not query_state or not cookie_state:
        raise OAuthStateError("missing state")

    # Burn the server-side record first so any attempt consumes it.
    record = store.pop(hash_state(query_state))

    if not hmac.compare_digest(
        query_state.encode("utf-8"), cookie_state.encode("utf-8")
    ):
        raise OAuthStateError("state mismatch")
    if record is None:
        raise OAuthStateError("unknown or already used state")
    if record.expires_at <= now:
        raise OAuthStateError("state expired")
    return record.code_verifier
