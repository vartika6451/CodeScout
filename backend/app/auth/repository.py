"""Persistence for users, sessions, OAuth state and audit events.

The store takes an injected connection factory returning a psycopg-style
connection (context manager with cursor()/commit()), so tests can fake it.
"""

import json
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from app.auth.oauth import StateRecord
from app.auth.redaction import mask_secrets


PURGE_OAUTH_STATES_SQL = "DELETE FROM oauth_states WHERE expires_at <= %s"
PURGE_SESSIONS_SQL = (
    "DELETE FROM sessions WHERE expires_at <= %s OR revoked_at IS NOT NULL"
)


class AuthStore:
    def __init__(self, connection_factory: Callable[[], Any]):
        self._connect = connection_factory

    def _run(self, sql: str, params: tuple, fetch: str = "none"):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                if fetch == "one":
                    row = cur.fetchone()
                elif fetch == "all":
                    row = cur.fetchall()
                else:
                    row = None
            conn.commit()
        return row

    # users -----------------------------------------------------------------
    def upsert_user(
        self,
        github_id: int,
        login: str,
        name: Optional[str],
        avatar_url: Optional[str],
        encrypted_token: Optional[str],
    ) -> Dict[str, Any]:
        row = self._run(
            """
            INSERT INTO users
                (github_id, login, name, avatar_url, encrypted_github_token, last_login_at)
            VALUES (%s, %s, %s, %s, %s, now())
            ON CONFLICT (github_id) DO UPDATE SET
                login = EXCLUDED.login,
                name = EXCLUDED.name,
                avatar_url = EXCLUDED.avatar_url,
                encrypted_github_token = COALESCE(
                    EXCLUDED.encrypted_github_token, users.encrypted_github_token),
                last_login_at = now()
            RETURNING id, login, name, avatar_url
            """,
            (github_id, login, name, avatar_url, encrypted_token),
            fetch="one",
        )
        return {"id": row[0], "login": row[1], "name": row[2], "avatar_url": row[3]}

    def get_encrypted_token(self, user_id: int) -> Optional[str]:
        row = self._run(
            "SELECT encrypted_github_token FROM users WHERE id = %s",
            (user_id,),
            fetch="one",
        )
        return row[0] if row else None

    # sessions --------------------------------------------------------------
    def create_session(self, user_id: int, session_hash: str, expires_at: datetime) -> None:
        self._run(
            "INSERT INTO sessions (session_hash, user_id, expires_at) VALUES (%s, %s, %s)",
            (session_hash, user_id, expires_at),
        )

    def get_session_user(self, session_hash: str, now: datetime) -> Optional[Dict[str, Any]]:
        """Return the user for an active (unexpired, unrevoked) session."""
        row = self._run(
            """
            SELECT u.id, u.login, u.name, u.avatar_url
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.session_hash = %s AND s.revoked_at IS NULL AND s.expires_at > %s
            """,
            (session_hash, now),
            fetch="one",
        )
        if not row:
            return None
        return {"id": row[0], "login": row[1], "name": row[2], "avatar_url": row[3]}

    def revoke_session(self, session_hash: str, now: datetime) -> None:
        self._run(
            "UPDATE sessions SET revoked_at = %s WHERE session_hash = %s AND revoked_at IS NULL",
            (now, session_hash),
        )

    # oauth state (implements oauth.StateStore) -----------------------------
    def save(self, state_hash: str, code_verifier: str, expires_at: datetime) -> None:
        self._run(
            "INSERT INTO oauth_states (state_hash, code_verifier, expires_at) VALUES (%s, %s, %s)",
            (state_hash, code_verifier, expires_at),
        )

    def pop(self, state_hash: str) -> Optional[StateRecord]:
        row = self._run(
            "DELETE FROM oauth_states WHERE state_hash = %s RETURNING code_verifier, expires_at",
            (state_hash,),
            fetch="one",
        )
        return StateRecord(code_verifier=row[0], expires_at=row[1]) if row else None

    def purge_expired(self, now: datetime) -> None:
        """Delete expired OAuth states and expired or revoked sessions."""
        self._run(PURGE_OAUTH_STATES_SQL, (now,))
        self._run(PURGE_SESSIONS_SQL, (now,))

    # audit -----------------------------------------------------------------
    def record_audit(
        self,
        action: str,
        user_id: Optional[int] = None,
        repository: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
        ip: Optional[str] = None,
    ) -> None:
        safe_detail = mask_secrets(json.dumps(detail or {}, default=str))
        self._run(
            """
            INSERT INTO audit_events (user_id, action, repository, detail, ip)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, action, repository, safe_detail, ip),
        )
