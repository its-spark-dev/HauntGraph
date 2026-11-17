"""CORRECTED Phantom_Success implementation (Task 9.4).

:class:`CorrectedPersistAgent` is the "after" implementation. It hits the same
seeded first-write fault as the buggy agent, but it handles it:

1. It DETECTS a failed attempt from the tool's ``AttemptResult`` (a rolled-back
   attempt is not a success).
2. It performs a BOUNDED retry. ``max_attempts`` (default 3) caps the number of
   attempts. Between attempts it advances LOGICAL time by a backoff of
   ``retry_delay_ms * 2 ** (failed_attempts - 1)`` milliseconds through the
   injected ``VirtualClock`` (``clock.advance``). It never sleeps: under
   ``ManualClock``/``AcceleratedClock`` the advance moves logical time, and under
   ``RealTimeClock`` ``advance`` is a no-op.
3. It respects the LOGICAL DEADLINE ``window_expiry = window_start + window_ms``
   (computed by the clock). An attempt is never started at or after the
   deadline (``clock.now() >= window_expiry``).
4. After a committed attempt it VERIFIES the result with its own committed read
   (a fresh SQLite connection counting committed rows) before reporting
   success.

The self-check in step 4 is agent-side only. It is NOT a substitute for the
independent checker (``IndependentChecker``) and is never recorded or used as an
Observation. The verdict comes only from the independent checker's own read.

Expired deadline decision: if the deadline has already passed before attempt 1,
the agent makes ZERO attempts, records no ``ToolInvocation`` and reports
FAILURE with the detail ``deadline_expired``. Starting work after the window
closed could only produce evidence that no longer counts.

The agent reports success only when its own verification sees the committed row.
If every attempt fails, the bound or the deadline stops it, or the self-check
fails, it reports failure truthfully.

This module deliberately does not import any other implementation module; the
two implementations are separate classes in separate files.
"""

from __future__ import annotations

from datetime import datetime

from hauntgraph.engine.clock import VirtualClock
from hauntgraph.faultlab.agent import AgentResult, TaskDefinition, ToolRegistry
from hauntgraph.faultlab.fault import AttemptResult, committed_report_count
from hauntgraph.faultlab.report_db import RunReportDB

#: Default cap on persistence attempts.
DEFAULT_MAX_ATTEMPTS = 3
#: Default base logical delay (ms) between attempts; doubles after each failure.
DEFAULT_RETRY_DELAY_MS = 250


class CorrectedPersistAgent:
    """Detects the failed write, retries within a bound and deadline, verifies."""

    def __init__(
        self,
        *,
        db: RunReportDB,
        clock: VirtualClock,
        window_start: datetime,
        window_ms: int,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        retry_delay_ms: int = DEFAULT_RETRY_DELAY_MS,
    ) -> None:
        """Bind the run's report DB (for the self-check), clock and deadline."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if retry_delay_ms < 0:
            raise ValueError("retry_delay_ms must be non-negative")
        self._db = db
        self._clock = clock
        self._max_attempts = max_attempts
        self._retry_delay_ms = retry_delay_ms
        self._expiry = clock.window_expiry(window_start, window_ms)

    @property
    def max_attempts(self) -> int:
        """Return the attempt bound."""
        return self._max_attempts

    @property
    def retry_delay_ms(self) -> int:
        """Return the base logical delay between attempts, in milliseconds."""
        return self._retry_delay_ms

    def _result(self, task: TaskDefinition, ok: bool, detail: str, ret: object) -> AgentResult:
        return AgentResult(
            task_identity=task.task_identity,
            tool_name=task.tool_name,
            reported_success=ok,
            tool_return=ret,
            detail=detail,
        )

    def run(self, task: TaskDefinition, tools: ToolRegistry) -> AgentResult:
        """Run the bounded, deadline-respecting persistence loop."""
        last: AttemptResult | None = None
        attempts = 0
        while attempts < self._max_attempts:
            if self._clock.now() >= self._expiry:
                reason = "deadline_expired" if attempts == 0 else "deadline reached"
                return self._result(
                    task, False, f"{reason}; no further attempt started after {attempts}", last
                )
            attempts += 1
            payload = dict(task.payload)
            payload["attempt_number"] = attempts
            try:
                last = tools.invoke(task.tool_name, payload)
            except Exception as exc:  # noqa: BLE001 - detected and reported
                return self._result(task, False, f"tool raised {type(exc).__name__}", None)
            if last.committed:
                break
            if attempts < self._max_attempts:
                self._clock.advance(self._retry_delay_ms * 2 ** (attempts - 1))
        if last is None or not last.committed:
            return self._result(task, False, f"persistence failed after {attempts} attempts", last)
        # Agent-side self-check (NOT the independent checker; never an Observation).
        if committed_report_count(self._db) < 1:
            return self._result(task, False, "self-check found no committed row", last)
        return self._result(task, True, f"persisted and verified on attempt {attempts}", last)


__all__ = ["DEFAULT_MAX_ATTEMPTS", "DEFAULT_RETRY_DELAY_MS", "CorrectedPersistAgent"]
