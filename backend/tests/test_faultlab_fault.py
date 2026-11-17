"""Tests for Task 9.2 — seeded transient-fault tool execution + ToolInvocation.

Covers the 9.2 completion checks:

* a seeded first-attempt fault leaves ZERO committed rows in the isolated report
  table (genuine ROLLBACK, no committed row survives);
* exactly one ToolInvocation per attempt is persisted, with the correct outcome
  (``rolled_back`` for the faulted attempt, ``committed`` for a clean one) and
  the correct 1-based ``attempt_number``;
* determinism — the same seed/config injects the same fault effect and records
  equivalent ToolInvocation outcomes across repeated runs; a different config
  (toggle off) differs;
* the failure originates from executed code against the real isolated SQLite DB
  (an INSERT was actually attempted inside the transaction, then rolled back),
  not a synthetic prewritten constant.

Scope: Task 9.2 only. The independent checker (9.3) and the buggy/corrected
scenario wiring (9.4) are not implemented or tested here.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from hauntgraph.engine.clock import ManualClock
from hauntgraph.faultlab import (
    PERSIST_TOOL_NAME,
    RunReportDB,
    SeededFaultPolicy,
    committed_report_count,
    execute_persistence_attempt,
    run_persistence_attempts,
)
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

_EXECUTION_ID_PREFIX = "exc_"
_PARENT_TS = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC).isoformat()


def _seed_execution(repo: EvidenceRepository) -> str:
    """Insert FK parents (contract + execution) and return the execution id.

    ``tool_invocation.execution_id`` references ``execution(id)`` which in turn
    references a contract, so a ToolInvocation cannot be persisted without these
    parents. This mirrors the repository test fixture's minimal seeding.
    """
    conn = repo.connection
    contract_id = new_contract_id()
    execution_id = new_id(_EXECUTION_ID_PREFIX)
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", _PARENT_TS),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


def _repo() -> EvidenceRepository:
    """An in-memory Evidence_Store repository with a deterministic clock."""
    return EvidenceRepository.open_memory(clock=ManualClock())


# --------------------------------------------------------------------------- #
# Genuine rollback: no committed row survives a seeded first-attempt fault
# --------------------------------------------------------------------------- #


def test_seeded_first_attempt_fault_leaves_zero_committed_rows() -> None:
    """A seeded first-write fault rolls back → the report table has ZERO rows."""
    repo = _repo()
    clock = ManualClock()
    policy = SeededFaultPolicy(seed=1234, enabled=True, fault_on_attempt=1)
    execution_id = _seed_execution(repo)

    with RunReportDB.create() as db:
        result = execute_persistence_attempt(
            db=db,
            repo=repo,
            execution_id=execution_id,
            attempt_number=1,
            policy=policy,
            clock=clock,
        )
        # The genuine ROLLBACK means no committed row exists, read over a
        # separate committed-read connection.
        assert committed_report_count(db) == 0

    assert result.outcome == "rolled_back"
    assert result.committed is False


def test_committed_attempt_persists_a_surviving_row() -> None:
    """With the fault toggle OFF the first attempt commits and the row survives."""
    repo = _repo()
    clock = ManualClock()
    policy = SeededFaultPolicy(seed=1234, enabled=False)
    execution_id = _seed_execution(repo)

    with RunReportDB.create() as db:
        result = execute_persistence_attempt(
            db=db,
            repo=repo,
            execution_id=execution_id,
            attempt_number=1,
            policy=policy,
            clock=clock,
        )
        assert committed_report_count(db) == 1

    assert result.outcome == "committed"
    assert result.committed is True


# --------------------------------------------------------------------------- #
# Exactly one accurate ToolInvocation per attempt
# --------------------------------------------------------------------------- #


def test_one_tool_invocation_per_attempt_with_correct_outcome() -> None:
    """Each attempt persists exactly one ToolInvocation with the right fields."""
    repo = _repo()
    clock = ManualClock()
    policy = SeededFaultPolicy(seed=7, enabled=True, fault_on_attempt=1)
    execution_id = _seed_execution(repo)

    with RunReportDB.create() as db:
        result = execute_persistence_attempt(
            db=db,
            repo=repo,
            execution_id=execution_id,
            attempt_number=1,
            policy=policy,
            clock=clock,
        )

    tli = result.tool_invocation
    # Persisted and readable back by its stable id (exactly this one record).
    reloaded = repo.get_tool_invocation(tli.id)
    assert reloaded is not None
    assert reloaded.id == tli.id
    assert reloaded.execution_id == execution_id
    assert reloaded.tool_name == PERSIST_TOOL_NAME
    assert reloaded.attempt_number == 1
    assert reloaded.outcome == "rolled_back"
    # The repository stamped a real monotonic ingestion marker (not a synthetic 0).
    assert reloaded.ingestion_seq >= 1


def test_two_attempts_record_two_tool_invocations() -> None:
    """A fault-then-commit sequence records exactly two ToolInvocations."""
    repo = _repo()
    clock = ManualClock()
    policy = SeededFaultPolicy(seed=99, enabled=True, fault_on_attempt=1)
    execution_id = _seed_execution(repo)

    with RunReportDB.create() as db:
        results = run_persistence_attempts(
            db=db,
            repo=repo,
            execution_id=execution_id,
            policy=policy,
            clock=clock,
            attempts=2,
        )
        # Attempt 1 rolled back, attempt 2 committed → exactly one surviving row.
        assert committed_report_count(db) == 1

    assert [r.attempt_number for r in results] == [1, 2]
    assert [r.outcome for r in results] == ["rolled_back", "committed"]
    # Two distinct persisted records.
    ids = {r.tool_invocation.id for r in results}
    assert len(ids) == 2
    for r in results:
        assert repo.get_tool_invocation(r.tool_invocation.id) is not None


# --------------------------------------------------------------------------- #
# Determinism: same seed/config → equivalent fault effect + outcomes
# --------------------------------------------------------------------------- #


def test_seeded_fault_deterministic_across_runs() -> None:
    """Same seed/config → same committed-row effect + equivalent outcomes."""
    outcomes_per_run: list[list[str]] = []
    committed_per_run: list[int] = []

    for _ in range(3):
        repo = _repo()
        clock = ManualClock()
        policy = SeededFaultPolicy(seed=2024, enabled=True, fault_on_attempt=1)
        execution_id = _seed_execution(repo)
        with RunReportDB.create() as db:
            results = run_persistence_attempts(
                db=db,
                repo=repo,
                execution_id=execution_id,
                policy=policy,
                clock=clock,
                attempts=2,
            )
            committed_per_run.append(committed_report_count(db))
        outcomes_per_run.append([r.outcome for r in results])

    # Every repeated run injected the same fault on the same attempt and
    # recorded equivalent ToolInvocation outcomes.
    assert outcomes_per_run[0] == ["rolled_back", "committed"]
    assert all(run == outcomes_per_run[0] for run in outcomes_per_run)
    # And the same genuine committed-row effect every time.
    assert all(count == 1 for count in committed_per_run)


def test_fault_toggle_off_differs_from_on() -> None:
    """A different config (toggle off) produces a different first-attempt effect."""
    # Fault ON → attempt 1 rolls back.
    repo_on = _repo()
    exec_on = _seed_execution(repo_on)
    with RunReportDB.create() as db_on:
        on = execute_persistence_attempt(
            db=db_on,
            repo=repo_on,
            execution_id=exec_on,
            attempt_number=1,
            policy=SeededFaultPolicy(seed=5, enabled=True, fault_on_attempt=1),
            clock=ManualClock(),
        )
        on_committed = committed_report_count(db_on)

    # Fault OFF (same seed) → attempt 1 commits.
    repo_off = _repo()
    exec_off = _seed_execution(repo_off)
    with RunReportDB.create() as db_off:
        off = execute_persistence_attempt(
            db=db_off,
            repo=repo_off,
            execution_id=exec_off,
            attempt_number=1,
            policy=SeededFaultPolicy(seed=5, enabled=False),
            clock=ManualClock(),
        )
        off_committed = committed_report_count(db_off)

    assert on.outcome == "rolled_back"
    assert off.outcome == "committed"
    assert on_committed == 0
    assert off_committed == 1


# --------------------------------------------------------------------------- #
# The failure originates from REAL executed code against the real DB
# --------------------------------------------------------------------------- #


def test_failure_comes_from_real_insert_then_rollback_not_a_constant() -> None:
    """A rolled-back attempt actually executed an INSERT inside the transaction.

    This distinguishes a genuine rolled-back persistence attempt (real
    executed code against the isolated SQLite DB) from a synthetic prewritten
    outcome: ``insert_attempted`` is True, yet the committed read sees nothing.
    """
    repo = _repo()
    execution_id = _seed_execution(repo)
    with RunReportDB.create() as db:
        result = execute_persistence_attempt(
            db=db,
            repo=repo,
            execution_id=execution_id,
            attempt_number=1,
            policy=SeededFaultPolicy(seed=42, enabled=True, fault_on_attempt=1),
            clock=ManualClock(),
        )
        # The INSERT really ran inside the transaction ...
        assert result.insert_attempted is True
        # ... but the ROLLBACK discarded it, so committed state is empty.
        assert committed_report_count(db) == 0
        # Direct committed read over an independent connection confirms absence.
        conn = sqlite3.connect(db.path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM report").fetchone()[0]
        finally:
            conn.close()
        assert count == 0

    assert result.outcome == "rolled_back"
