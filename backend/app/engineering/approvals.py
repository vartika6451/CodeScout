"""Approval gate state."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"


class ApprovalError(Exception):
    pass


@dataclass
class ApprovalRequest:
    id: str
    subject: str
    risk_level: str
    requested_by: str
    status: str = PENDING
    decided_by: str | None = None
    reason: str = ""
    created_at: float = field(default_factory=time.time)
    decided_at: float | None = None


class ApprovalGate:
    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}
        self._n = 0

    def request(self, subject: str, risk_level: str, requested_by: str) -> ApprovalRequest:
        self._n += 1
        req = ApprovalRequest(f"apr-{self._n}", subject, risk_level, requested_by)
        self._requests[req.id] = req
        return req

    def get(self, request_id: str) -> ApprovalRequest:
        try:
            return self._requests[request_id]
        except KeyError:
            raise ApprovalError(f"unknown approval {request_id}") from None

    def decide(self, request_id: str, approver: str, approve: bool, reason: str = "") -> ApprovalRequest:
        req = self.get(request_id)
        if req.status != PENDING:
            raise ApprovalError(f"approval {request_id} already {req.status}")
        if approver == req.requested_by:
            raise ApprovalError("requester cannot approve their own request")
        req.status = APPROVED if approve else REJECTED
        req.decided_by, req.reason, req.decided_at = approver, reason, time.time()
        return req

    def is_approved(self, request_id: str) -> bool:
        try:
            return self.get(request_id).status == APPROVED
        except ApprovalError:
            return False
