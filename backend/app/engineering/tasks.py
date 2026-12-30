"""Typed agent task state machine with budgets, cancellation, audit and trace."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

PENDING, RUNNING, AWAITING_APPROVAL = "pending", "running", "awaiting_approval"
CANCELLED, FAILED, COMPLETED = "cancelled", "failed", "completed"
TERMINAL = {CANCELLED, FAILED, COMPLETED}
TRANSITIONS = {
    PENDING: {RUNNING, CANCELLED},
    RUNNING: {AWAITING_APPROVAL, CANCELLED, FAILED, COMPLETED},
    AWAITING_APPROVAL: {RUNNING, CANCELLED, FAILED},
    CANCELLED: set(), FAILED: set(), COMPLETED: set(),
}


class InvalidTransition(Exception):
    pass


class BudgetExceeded(Exception):
    def __init__(self, kind: str):
        super().__init__(f"budget exceeded: {kind}")
        self.kind = kind


@dataclass
class Budget:
    max_iterations: int = 10
    max_steps: int = 50
    timeout_seconds: float = 300.0
    max_tokens: int = 100_000
    max_cost: float = 5.0


@dataclass
class AuditEntry:
    ts: float
    event: str
    detail: dict[str, Any]


@dataclass
class AgentTask:
    id: str
    goal: str
    budget: Budget = field(default_factory=Budget)
    clock: Callable[[], float] = time.monotonic
    state: str = PENDING
    iterations: int = 0
    steps: int = 0
    tokens: int = 0
    cost: float = 0.0
    failure_reason: str = ""
    audit_log: list[AuditEntry] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    _started: float | None = None
    _cancel: bool = False

    def __post_init__(self) -> None:
        self._log("created", goal=self.goal)

    def _log(self, event: str, **detail: Any) -> None:
        self.audit_log.append(AuditEntry(self.clock(), event, detail))

    def _transition(self, new: str) -> None:
        if new not in TRANSITIONS[self.state]:
            raise InvalidTransition(f"{self.state} -> {new}")
        self._log("transition", from_state=self.state, to_state=new)
        self.state = new

    def start(self) -> None:
        self._transition(RUNNING)
        self._started = self.clock()

    def request_approval(self, approval_id: str) -> None:
        self._transition(AWAITING_APPROVAL)
        self._log("approval_requested", approval_id=approval_id)

    def resume(self, approved: bool) -> None:
        if approved:
            self._transition(RUNNING)
        else:
            self.fail("approval rejected")

    def cancel(self) -> None:
        """Cooperative cancellation: immediate for non-running tasks, flagged for running."""
        if self.state in TERMINAL:
            return
        self._cancel = True
        self._log("cancel_requested")
        if self.state != RUNNING:
            self._transition(CANCELLED)

    def fail(self, reason: str) -> None:
        self.failure_reason = reason
        self._transition(FAILED)

    def complete(self, tests_passed: bool | None = None) -> None:
        """A task whose tests failed is never reported as completed."""
        if tests_passed is False:
            self.fail("tests failed")
            return
        self._transition(COMPLETED)

    def check(self) -> None:
        """Call before each unit of work. Raises and moves to a terminal state on violation."""
        if self.state != RUNNING:
            raise InvalidTransition(f"task is {self.state}, not running")
        if self._cancel:
            self._transition(CANCELLED)
            raise BudgetExceeded("cancelled")
        if self._started is not None and self.clock() - self._started > self.budget.timeout_seconds:
            self._exceed("timeout")
        b = self.budget
        for kind, used, limit in (("iterations", self.iterations, b.max_iterations),
                                  ("steps", self.steps, b.max_steps),
                                  ("tokens", self.tokens, b.max_tokens),
                                  ("cost", self.cost, b.max_cost)):
            if used >= limit and kind in ("iterations", "steps") or used > limit:
                self._exceed(kind)

    def _exceed(self, kind: str) -> None:
        self.fail(f"budget exceeded: {kind}")
        raise BudgetExceeded(kind)

    def record_step(self, name: str, tokens: int = 0, cost: float = 0.0, **info: Any) -> None:
        self.check()
        self.steps += 1
        self.tokens += tokens
        self.cost += cost
        self.trace.append({"step": self.steps, "name": name, "tokens": tokens,
                           "cost": cost, "ts": self.clock(), **info})
        self._log("step", name=name)
        if self.tokens > self.budget.max_tokens:
            self._exceed("tokens")
        if self.cost > self.budget.max_cost:
            self._exceed("cost")

    def next_iteration(self) -> None:
        self.check()
        self.iterations += 1
        self._log("iteration", n=self.iterations)
