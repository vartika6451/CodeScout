"""GitHub style webhook verification with replay protection and idempotent storage."""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Callable, Protocol

TIMESTAMP_WINDOW_SECONDS = 300


class WebhookError(Exception):
    pass


class InvalidSignature(WebhookError):
    pass


class ReplayDetected(WebhookError):
    pass


def compute_signature(secret: bytes, body: bytes) -> str:
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


def verify_signature(secret: bytes, body: bytes, header: str | None) -> None:
    """Verify X-Hub-Signature-256 using a constant-time compare."""
    if not secret:
        raise InvalidSignature("no secret configured")
    if not header or not header.startswith("sha256="):
        raise InvalidSignature("missing or malformed signature")
    expected = compute_signature(secret, body)
    if not hmac.compare_digest(expected.encode(), header.encode()):
        raise InvalidSignature("signature mismatch")


class DeliveryStore(Protocol):
    def seen(self, delivery_id: str) -> bool: ...
    def save(self, delivery_id: str, payload: Any) -> bool: ...


class InMemoryDeliveryStore:
    """save() is idempotent: returns True only for the first save of a delivery id."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def seen(self, delivery_id: str) -> bool:
        return delivery_id in self._data

    def save(self, delivery_id: str, payload: Any) -> bool:
        if delivery_id in self._data:
            return False
        self._data[delivery_id] = payload
        return True

    def get(self, delivery_id: str) -> Any:
        return self._data.get(delivery_id)


class WebhookReceiver:
    def __init__(self, secret: bytes, store: DeliveryStore | None = None,
                 window: int = TIMESTAMP_WINDOW_SECONDS, clock: Callable[[], float] = time.time):
        self.secret = secret
        self.store = store or InMemoryDeliveryStore()
        self.window = window
        self.clock = clock

    def receive(self, body: bytes, signature: str | None, delivery_id: str | None,
                timestamp: float | None, payload: Any = None) -> bool:
        """Return True if newly accepted. Raises on bad signature, stale timestamp or replay."""
        verify_signature(self.secret, body, signature)
        if not delivery_id:
            raise WebhookError("missing delivery id")
        if timestamp is None or abs(self.clock() - timestamp) > self.window:
            raise ReplayDetected("timestamp outside window")
        if self.store.seen(delivery_id):
            raise ReplayDetected(f"delivery {delivery_id} already processed")
        return self.store.save(delivery_id, payload if payload is not None else body)
