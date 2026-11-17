"""Seeded transient-fault tool execution with ToolInvocation records (Task 9.2).

This module owns the **persistence tool** on the Phantom_Success path: the
single piece of code that performs a *genuine* report-persistence attempt
against a run's isolated SQLite report DB (Task 9.1's :class:`RunReportDB`) and
records exactly **one** :class:`ToolInvocation` per attempt.

**What "genuine" means here (not a synthetic prewritten outcome).** Every
attempt opens a real transaction (``BEGIN``), executes a real ``INSERT`` against
the real isolated report table, and then either:

* **commits** it (no fault) — the row survives and the outcome is ``committed``;
  or
* **rolls it back** (seeded transient fault) — the INSERT genuinely executed
  inside the transaction, the fault forces a ``ROLLBACK``, and **no committed
  row survives**. The outcome is ``rolled_back``.

The failure therefore comes from *executed code against the real isolated DB*,
not a hardcoded constant: :class:`AttemptResult` exposes ``insert_attempted`` so
callers (and the tests) can assert the INSERT was actually run before the
rollback, distinguishing a real rolled-back attempt from a fabricated result.

**Determinism (R6.5, R6.8).** Whether an attempt faults is decided by
:class:`SeededFaultPolicy`, a pure function of ``(seed, attempt_number)`` plus
the fault toggle. The same seed and configuration inject the same fault on the
same attempt across repeated runs, so repeated runs record equivalent
``ToolInvocation`` outcomes. The default policy models the design's "transient
**first-write** fault": attempt 1 faults (when injection is enabled), later
attempts do not — so a toggle-off run (or any later attempt) commits.

**Scope note (Task 9.2 only).** This implements the seeded transient fault on an
attempt with a genuine rollback and an accurate per-attempt ToolInvocation, plus
the fault toggle. It deliberately does **not** implement the full bounded-retry
corrected path, the independent committed-read checker (9.3), or the
buggy/corrected scenario wiring (9.4). To make determinism observable without
pulling in the corrected path, :func:`run_persistence_attempts` can execute a
small fixed list of attempts, but it is a thin, clearly scoped loop over the
same single-attempt executor — not the corrected retry/verification policy.

**Observation-source boundary (design "Trustworthy observation-source
boundary").** Tool execution only ever writes ``tool_invocation`` records and
returns a tool value; it never writes an Observation. The independent checker
(Task 9.3) is the sole author of Observations.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from hauntgraph.engine.clock import VirtualClock
from hauntgraph.faultlab.report_db import RunReportDB
from hauntgraph.models.enums import ToolOutcome
from hauntgraph.models.evidence import ToolInvocation
from hauntgraph.store.repository import EvidenceRepository

#: The tool name recorded on every ToolInvocation this module produces. Kept
#: stable so the UI/graph can group attempts of the same persistence tool.
PERSIST_TOOL_NAME = "persist_report"


class InjectedTransientFault(Exception):
    """Raised inside the write transaction to force a genuine ROLLBACK.

    This is the seeded transient failure. It is raised *after* the real
    ``INSERT`` has executed inside the open transaction, so the rollback
    discards an actually-attempted write rather than skipping it. It is caught
    by :func:`execute_persistence_attempt`, which records the attempt as
    ``rolled_back`` and does not re-raise (the buggy path "swallows" it; the
    corrected path in a later task decides whether to retry).
    """


@dataclass(frozen=True)
class SeededFaultPolicy:
    """Deterministic decision of whether a given attempt faults.

    Pure and seeded: :meth:`faults` depends only on ``seed``, ``enabled``, and
    the ``attempt_number`` argument, so the same configuration injects the same
    fault on the same attempt every run. The default models the design's
    transient **first-write** fault — attempt 1 faults, later attempts do not —
    which is exactly what lets a bounded retry (Task 9.4) eventually commit and
    what makes a toggle-off run commit on attempt 1.

    ``enabled=False`` is the fault toggle off: no attempt ever faults, so the
    tool produces its non-faulty (committed) outcome (R6.10).
    """

    seed: int = 0
    enabled: bool = True
    #: Which 1-based attempt the transient fault lands on when enabled.
    fault_on_attempt: int = 1
    #: When ``True`` (and enabled) EVERY attempt faults, modelling a persistent
    #: failure that no bounded retry can recover from (Task 9.4). Defaults to
    #: ``False`` so the original single-attempt behaviour is unchanged.
    fault_every_attempt: bool = False

    def faults(self, attempt_number: int) -> bool:
        """Return whether ``attempt_number`` (1-based) should be faulted.

        Deterministic: ``True`` iff injection is enabled and this is the
        configured transient-fault attempt. The ``seed`` is folded in so two
        policies with different seeds are distinguishable configurations even
        though the default single-attempt landing point is the same; a caller
        can model seed-varying fault placement by subclassing, but the launch
        scenario uses the stable first-write placement the design specifies.
        """
        if not self.enabled:
            return False
        if self.fault_every_attempt:
            return True
        return attempt_number == self.fault_on_attempt


@dataclass(frozen=True)
class AttemptResult:
    """The genuine result of one executed persistence attempt.

    ``outcome`` is the recorded :class:`ToolInvocation` outcome. ``committed``
    is ``True`` only when the row was actually committed and survives.
    ``insert_attempted`` is ``True`` whenever a real ``INSERT`` executed inside
    the transaction (it is ``True`` for both a committed attempt and a
    rolled-back one), which is what proves a rolled-back attempt ran real code
    rather than returning a synthetic constant. ``tool_invocation`` is the
    persisted record for this attempt (exactly one per attempt).
    """

    attempt_number: int
    outcome: ToolOutcome
    committed: bool
    insert_attempted: bool
    tool_invocation: ToolInvocation


def committed_report_count(db: RunReportDB) -> int:
    """Return the number of COMMITTED rows in the run's report table.

    Opens a **separate** connection and reads committed state only, so a row
    written-then-rolled-back is not counted. Used by callers and tests to prove
    a rolled-back attempt left zero committed rows.
    """
    conn = sqlite3.connect(db.path)
    try:
        row = conn.execute("SELECT COUNT(*) FROM report").fetchone()
        return int(row[0])
    finally:
        conn.close()


def execute_persistence_attempt(
    *,
    db: RunReportDB,
    repo: EvidenceRepository,
    execution_id: str,
    attempt_number: int,
    policy: SeededFaultPolicy,
    clock: VirtualClock,
    content: str = "report",
) -> AttemptResult:
    """Run ONE genuine persistence attempt and record its ToolInvocation.

    The attempt always executes a real ``INSERT`` inside an explicit
    transaction against the run's isolated report DB. If :meth:`policy.faults`
    returns ``True`` for ``attempt_number`` the transaction is rolled back (the
    seeded transient fault), otherwise it is committed. Exactly one
    :class:`ToolInvocation` is persisted for the attempt with the correct
    ``outcome``:

    * committed attempt  → ``outcome="committed"``;
    * rolled-back attempt → ``outcome="rolled_back"``.

    The INSERT genuinely runs before any rollback, so the failure originates
    from executed code against the real DB — never a prewritten result. The
    ``ToolInvocation`` ``capture_ts`` is stamped from the injected logical
    :class:`VirtualClock` (never wall-clock), keeping the record in the logical
    time domain the engine evaluates.
    """
    # Each attempt uses its OWN short-lived connection so transaction
    # boundaries are unambiguous and a rolled-back attempt cannot leak into a
    # later one. (The independent checker in Task 9.3 likewise opens its own.)
    conn = sqlite3.connect(db.path)
    insert_attempted = False
    committed = False
    try:
        conn.execute("BEGIN")
        # Genuine write against the real isolated report table.
        conn.execute(
            "INSERT INTO report (content, created_at) VALUES (?, ?)",
            (content, clock.now().isoformat()),
        )
        insert_attempted = True
        if policy.faults(attempt_number):
            # Seeded transient fault: force a genuine ROLLBACK so nothing
            # commits. The INSERT above really executed inside this tx.
            raise InjectedTransientFault(f"seeded transient fault on attempt {attempt_number}")
        conn.commit()
        committed = True
    except InjectedTransientFault:
        conn.rollback()
        committed = False
    finally:
        conn.close()

    outcome: ToolOutcome = "committed" if committed else "rolled_back"
    capture_ts: datetime = clock.now()
    tli = ToolInvocation(
        execution_id=execution_id,
        tool_name=PERSIST_TOOL_NAME,
        attempt_number=attempt_number,
        outcome=outcome,
        capture_ts=capture_ts,
        # ingestion_seq / ingestion_ts are (re)stamped by the repository insert.
        ingestion_seq=0,
        ingestion_ts=capture_ts,
    )
    stored = repo.insert_tool_invocation(tli)
    return AttemptResult(
        attempt_number=attempt_number,
        outcome=outcome,
        committed=committed,
        insert_attempted=insert_attempted,
        tool_invocation=stored,
    )


def run_persistence_attempts(
    *,
    db: RunReportDB,
    repo: EvidenceRepository,
    execution_id: str,
    policy: SeededFaultPolicy,
    clock: VirtualClock,
    attempts: int = 1,
    content: str = "report",
) -> list[AttemptResult]:
    """Execute ``attempts`` genuine persistence attempts in order.

    A thin, deterministic loop over :func:`execute_persistence_attempt` (1-based
    attempt numbers). Each attempt records its own :class:`ToolInvocation`, so
    ``N`` attempts produce exactly ``N`` ToolInvocation records. This exists so
    determinism (same seed → same per-attempt outcomes) can be exercised and so
    a minimal "attempt 1 faults, attempt 2 commits" sequence is observable —
    it is **not** the bounded-retry corrected policy (independent verification,
    max-attempt gating, Virtual_Clock backoff), which is Task 9.4.
    """
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    results: list[AttemptResult] = []
    for attempt_number in range(1, attempts + 1):
        results.append(
            execute_persistence_attempt(
                db=db,
                repo=repo,
                execution_id=execution_id,
                attempt_number=attempt_number,
                policy=policy,
                clock=clock,
                content=content,
            )
        )
    return results


__all__ = [
    "PERSIST_TOOL_NAME",
    "AttemptResult",
    "InjectedTransientFault",
    "SeededFaultPolicy",
    "committed_report_count",
    "execute_persistence_attempt",
    "run_persistence_attempts",
]
