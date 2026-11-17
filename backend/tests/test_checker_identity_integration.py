"""Cross-task integration: real IndependentChecker output -> default identity (6.2 x 9.3)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    default_identity,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.faultlab import INDEPENDENT_CHECKER_SOURCE as FAULTLAB_SOURCE
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

WINDOW_MS = 5000
COND_ID = "cnd_target"


def _cond() -> ContractCondition:
    return ContractCondition(
        id=COND_ID, observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )


def _seed(repo: EvidenceRepository) -> str:
    conn = repo.connection
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", "2025-01-01T12:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (COND_ID, contract_id, "report_db.rows", '{"operator": "exists"}', WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


@pytest.fixture
def env() -> Iterator[tuple[RunReportDB, ManualClock, EvidenceRepository, str, IndependentChecker]]:
    clock = ManualClock()
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        exe = _seed(repo)
        yield db, clock, repo, exe, IndependentChecker(db=db, repo=repo, clock=clock)
        repo.close()


def _commit_row(db, repo, exe, clock) -> None:
    res = execute_persistence_attempt(
        db=db,
        repo=repo,
        execution_id=exe,
        attempt_number=1,
        policy=SeededFaultPolicy(enabled=False),
        clock=clock,
    )
    assert res.committed


def _drop_rows(db: RunReportDB) -> None:
    with sqlite3.connect(db.path) as conn:
        conn.execute("DELETE FROM report")


def _check(checker, exe, start) -> Observation:
    return checker.check(
        execution_id=exe, window_start=start, window_ms=WINDOW_MS, condition_id=COND_ID
    )


def test_checker_source_is_single_constant_and_trusted_by_default(env) -> None:
    _db, clock, _repo, exe, checker = env
    assert FAULTLAB_SOURCE is INDEPENDENT_CHECKER_SOURCE
    assert INDEPENDENT_CHECKER_SOURCE == "independent_checker"
    obs = _check(checker, exe, clock.now())
    assert obs.source == INDEPENDENT_CHECKER_SOURCE
    assert default_identity(obs) is not None
    attacker = obs.model_copy(update={"source": "attacker-label"})
    assert default_identity(attacker) is None
    assert TrustedProvenanceIdentity()(attacker) is None


def test_real_same_snapshot_positive_and_authoritative_negative_is_conflict(env) -> None:
    db, clock, repo, exe, checker = env
    start = clock.now()
    clock.advance(WINDOW_MS)  # at the deadline: absence is authoritative
    _commit_row(db, repo, exe, clock)
    p = _check(checker, exe, start)
    _drop_rows(db)
    n = _check(checker, exe, start)  # same logical instant, no clock advance
    assert (p.observation_type, n.observation_type) == ("positive", "authoritative_negative")
    assert p.capture_ts == n.capture_ts
    assert is_irreconcilable(p, n, _cond())
    expiry = clock.window_expiry(start, WINDOW_MS)
    result = evaluate_condition(_cond(), [p, n], clock.now(), repo.committed_seq_cutoff(), expiry)
    assert result.result == "INCONCLUSIVE"
    finding = result.conflict_finding
    assert finding is not None and finding.kind == "conflict"
    assert set(finding.observation_ids) == {p.id, n.id}


def test_real_different_snapshot_transition_is_satisfied_not_conflict(env) -> None:
    db, clock, repo, exe, checker = env
    start = clock.now()
    clock.advance(WINDOW_MS)
    n = _check(checker, exe, start)  # authoritative absence at the deadline
    clock.advance(1000)
    _commit_row(db, repo, exe, clock)  # row lands later (allowed transition)
    p = _check(checker, exe, start)
    assert (n.observation_type, p.observation_type) == ("authoritative_negative", "positive")
    assert p.capture_ts != n.capture_ts
    assert not is_irreconcilable(p, n, _cond())
    later_window = clock.window_expiry(clock.now(), WINDOW_MS)  # positive is inside the window
    result = evaluate_condition(
        _cond(), [n, p], clock.now(), repo.committed_seq_cutoff(), later_window
    )
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None
