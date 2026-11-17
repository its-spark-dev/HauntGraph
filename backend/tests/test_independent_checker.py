"""Tests for Task 9.3 — independent committed-read checker (separate connection).

Covers: rollback invisible, retry-within-window positive, pre-deadline
provisional_negative, deadline authoritative_negative, checker_error (never a
fabricated negative), manual + accelerated clock determinism (no real sleeping),
server-assigned source, and observation payload redaction allowlist fit.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from hauntgraph.engine.clock import AcceleratedClock, ManualClock
from hauntgraph.faultlab import (
    INDEPENDENT_CHECKER_SOURCE,
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

_PARENT_TS = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC).isoformat()
_WINDOW_MS = 5000
_COND = ContractCondition(
    id="cnd_exists", observable_source="report_db.rows", predicate=Predicate(operator="exists")
)


def _seed_execution(repo: EvidenceRepository) -> str:
    conn = repo.connection
    contract_id = new_contract_id()
    execution_id = new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", _PARENT_TS),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (_COND.id, contract_id, _COND.observable_source, '{"operator": "exists"}', _WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


@pytest.fixture
def db() -> Iterator[RunReportDB]:
    with RunReportDB.create() as handle:
        yield handle


def _setup(db: RunReportDB, clock):
    repo = EvidenceRepository.open_memory(clock=clock)
    execution_id = _seed_execution(repo)
    checker = IndependentChecker(
        db=db, repo=repo, clock=clock, condition=_COND, contract_version="1"
    )
    return repo, execution_id, checker


def _attempt(db, repo, execution_id, clock, attempt, fault):
    return execute_persistence_attempt(
        db=db,
        repo=repo,
        execution_id=execution_id,
        attempt_number=attempt,
        policy=SeededFaultPolicy(enabled=fault),
        clock=clock,
    )


def test_cross_connection_committed_read_rollback_invisible(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    start = clock.now()
    res = _attempt(db, repo, exe, clock, 1, fault=True)
    assert res.insert_attempted and not res.committed
    obs = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert obs.observation_type == "provisional_negative"
    assert obs.payload["present"] is False and obs.payload["row_count"] == 0


def test_retry_committed_within_window_is_positive(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    start = clock.now()
    _attempt(db, repo, exe, clock, 1, fault=True)
    clock.advance(1000)
    assert _attempt(db, repo, exe, clock, 2, fault=False).committed
    obs = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert obs.observation_type == "positive"
    assert obs.capture_ts <= clock.window_expiry(start, _WINDOW_MS)
    assert obs.payload["row_count"] == 1


def test_deadline_absence_is_authoritative_only_at_or_after_expiry(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    start = clock.now()
    _attempt(db, repo, exe, clock, 1, fault=True)
    clock.advance(_WINDOW_MS - 1)
    before = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert before.observation_type == "provisional_negative"
    clock.advance(1)  # now == expiry
    at = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert at.observation_type == "authoritative_negative"
    assert at.capture_ts == clock.now()


def test_checker_error_when_evidence_unavailable_not_a_negative():
    clock = ManualClock()
    gone = RunReportDB.create()
    repo, exe, checker = _setup(gone, clock)
    gone.teardown()  # report DB file no longer exists -> read cannot complete
    clock.advance(_WINDOW_MS + 10)  # even past the deadline
    obs = checker.check(execution_id=exe, window_start=ManualClock().now(), window_ms=_WINDOW_MS)
    assert obs.observation_type == "checker_error"
    assert obs.observation_type not in ("authoritative_negative", "provisional_negative")


def test_checker_error_when_table_missing(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    import sqlite3

    with sqlite3.connect(db.path) as conn:
        conn.execute("DROP TABLE report")
    obs = checker.check(execution_id=exe, window_start=clock.now(), window_ms=_WINDOW_MS)
    assert obs.observation_type == "checker_error"


def test_accelerated_clock_reaches_deadline_without_sleeping(db):
    clock = AcceleratedClock(factor=1.0, start=datetime(2025, 1, 1, tzinfo=UTC))
    repo, exe, checker = _setup(db, clock)
    start = clock.now()
    _attempt(db, repo, exe, clock, 1, fault=True)
    wall0 = time.monotonic()
    pre = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert pre.observation_type == "provisional_negative"
    clock.advance(_WINDOW_MS)
    post = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
    assert post.observation_type == "authoritative_negative"
    assert time.monotonic() - wall0 < 2.0  # no real 5 s wait
    # And a committed retry is visible under the accelerated clock too.
    fresh_start = clock.now()
    _attempt(db, repo, exe, clock, 2, fault=False)
    assert (
        checker.check(
            execution_id=exe, window_start=fresh_start, window_ms=_WINDOW_MS
        ).observation_type
        == "positive"
    )


def test_manual_clock_is_deterministic_across_runs():
    def run() -> tuple[str, str, str]:
        with RunReportDB.create() as d:
            clock = ManualClock()
            repo, exe, checker = _setup(d, clock)
            start = clock.now()
            _attempt(d, repo, exe, clock, 1, fault=True)
            a = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
            clock.advance(_WINDOW_MS)
            b = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
            _attempt(d, repo, exe, clock, 2, fault=False)
            c = checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS)
            return a.observation_type, b.observation_type, c.observation_type

    assert run() == run() == ("provisional_negative", "authoritative_negative", "positive")


def test_checker_assigns_source_server_side(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    params = inspect.signature(IndependentChecker.check).parameters
    assert "source" not in params and "tool_result" not in params and "claim" not in params
    with pytest.raises(TypeError):
        checker.check(  # type: ignore[call-arg]
            execution_id=exe,
            window_start=clock.now(),
            window_ms=_WINDOW_MS,
            source="agent_claim",
        )
    obs = checker.check(execution_id=exe, window_start=clock.now(), window_ms=_WINDOW_MS)
    assert obs.source == INDEPENDENT_CHECKER_SOURCE
    assert repo.get_observation(obs.id).source == INDEPENDENT_CHECKER_SOURCE


def test_observation_payload_survives_redaction_allowlist(db):
    clock = ManualClock()
    repo, exe, checker = _setup(db, clock)
    start = clock.now()
    _attempt(db, repo, exe, clock, 1, fault=False)
    pos = repo.get_observation(
        checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS).id
    )
    assert set(pos.payload) == {"present", "row_count", "source", "checked_at"}
    assert pos.payload["present"] is True and pos.payload["row_count"] == 1
    db.teardown()
    err = repo.get_observation(
        checker.check(execution_id=exe, window_start=start, window_ms=_WINDOW_MS).id
    )
    assert err.observation_type == "checker_error"
    assert set(err.payload) == {"error", "note", "source", "checked_at"}


def test_is_fixture_round_trips_and_defaults_false(db):
    clock = ManualClock(start=datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC))
    repo = EvidenceRepository.open_memory(clock=clock)
    try:
        execution_id = _seed_execution(repo)
        for flag in (False, True):
            kwargs = {} if flag is False else {"is_fixture": True}
            checker = IndependentChecker(
                db=db, repo=repo, clock=clock, condition=_COND, contract_version="1", **kwargs
            )
            obs = checker.check(
                execution_id=execution_id, window_start=clock.now(), window_ms=_WINDOW_MS
            )
            assert obs.is_fixture is flag
            assert repo.get_observation(obs.id).is_fixture is flag
    finally:
        repo.close()
