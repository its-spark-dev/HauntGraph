"""Genuine ``execution.end_ts`` at run completion (Task 13.4, R8).

Real scenario runs, a real repository and the real API; no fake verdict objects. The
completion time is the run clock's logical time when the agent's ``run()`` returned,
captured before the independent checker's reads and the evaluation.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from hauntgraph.engine.clock import AcceleratedClock, ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab import PERSIST_TOOL_NAME
from hauntgraph.faultlab.agent import ToolRegistry
from hauntgraph.orchestration import single_run
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START, run_phantom_success_slice
from hauntgraph.orchestration.single_run import (
    get_or_create_scenario_contract,
    run_single_implementation,
)
from hauntgraph.store.repository import EvidenceRepository, ExecutionCompletionError

from tests.api_support import make_client, open_repo, run

START = LOGICAL_START


class SteppingClock(ManualClock):
    """A manual clock whose logical time moves 1 ms on every read (deterministic)."""

    def now(self) -> datetime:
        self.advance(1)
        return super().now()


def _run(
    db: Path, impl: str, clock, *, seed: int = 1234, fault: bool = True, window_ms: int = 5000
):
    repo = EvidenceRepository.open(str(db), clock=clock)
    try:
        contract = get_or_create_scenario_contract(repo, clock, window_ms)
        res = run_single_implementation(
            repo, clock, contract, impl, seed=seed, fault_enabled=fault  # type: ignore[arg-type]
        )
        row = repo.get_execution(res.execution_id)
        current = select_current(VerdictHistoryWriter(repo.connection).history(res.execution_id))
        assert row is not None and current is not None
        return res, row, current
    finally:
        repo.close()


def test_buggy_run_completes_when_agent_returns(tmp_path) -> None:
    _, row, current = _run(tmp_path / "e.sqlite3", "buggy", ManualClock(start=START))
    # the buggy agent returns without any logical time passing: completion == start
    assert row.start_ts == START and row.end_ts == START
    # the independent evaluation happened strictly later (window advanced) and is not the end
    assert current.evaluation_time == START + timedelta(milliseconds=5000)
    assert row.end_ts < current.evaluation_time


def test_corrected_success_completes_after_retry_backoff(tmp_path) -> None:
    _, row, current = _run(tmp_path / "e.sqlite3", "corrected", ManualClock(start=START))
    # attempt 1 rolled back, 250 ms logical backoff, attempt 2 committed, agent returns
    assert row.end_ts == START + timedelta(milliseconds=250)
    assert row.start_ts <= row.end_ts <= current.evaluation_time
    assert current.verdict == "VERIFIED"


def test_corrected_deadline_expired_completes_with_zero_attempts(tmp_path) -> None:
    db = tmp_path / "e.sqlite3"
    # a 1 ms window on a clock that moves 1 ms per read: the deadline has passed before attempt 1
    res, row, current = _run(db, "corrected", SteppingClock(start=START), window_ms=1)
    repo = open_repo(db)
    try:
        assert repo.list_tool_invocations(res.execution_id) == []
        (claim,) = repo.list_claims(res.execution_id)
        assert claim.reported_status == "failure" and "deadline_expired" in claim.detail["detail"]
    finally:
        repo.close()
    assert row.end_ts is not None and row.start_ts < row.end_ts
    assert row.end_ts >= START + timedelta(milliseconds=1)  # at/after the deadline
    assert row.end_ts <= current.evaluation_time and current.verdict != "VERIFIED"


def test_tool_exception_run_completes_as_failure(tmp_path, monkeypatch) -> None:
    def boom(payload):
        raise RuntimeError("tool exploded")

    monkeypatch.setattr(
        single_run, "build_persistence_tools", lambda **_: ToolRegistry({PERSIST_TOOL_NAME: boom})
    )
    db = tmp_path / "e.sqlite3"
    res, row, _ = _run(db, "corrected", ManualClock(start=START))
    repo = open_repo(db)
    try:
        (claim,) = repo.list_claims(res.execution_id)
        assert claim.reported_status == "failure"
    finally:
        repo.close()
    assert row.end_ts == START  # the agent returned its truthful failure; nothing advanced


def test_agent_raising_leaves_run_explicitly_incomplete(tmp_path, monkeypatch) -> None:
    def explode(self, task, tools):
        raise RuntimeError("agent crashed")

    monkeypatch.setattr(single_run.BuggyPersistAgent, "run", explode)
    db = tmp_path / "e.sqlite3"
    clock = ManualClock(start=START)
    repo = EvidenceRepository.open(str(db), clock=clock)
    try:
        contract = get_or_create_scenario_contract(repo, clock)
        with pytest.raises(RuntimeError, match="agent crashed"):
            run_single_implementation(repo, clock, contract, "buggy")
        (eid,) = [r[0] for r in repo.connection.execute("SELECT id FROM execution")]
        row = repo.get_execution(eid)
        assert row is not None and row.end_ts is None  # no completion invented
        assert repo.list_claims(eid) == [] and repo.list_observations(eid) == []
    finally:
        repo.close()


def test_end_ts_visible_through_api_and_gate_uses_it(tmp_path) -> None:
    db = tmp_path / "e.sqlite3"
    client = make_client(db)
    before = run(client, "buggy")["execution_id"]
    after = run(client, "corrected")["execution_id"]
    for eid in (before, after):
        body = client.get(f"/executions/{eid}").json()
        assert body["end_ts"] is not None
        assert datetime.fromisoformat(body["start_ts"]) <= datetime.fromisoformat(body["end_ts"])
    resp = client.post(
        "/fix-retest", json={"before_execution_id": before, "after_execution_id": after}
    )
    assert resp.status_code == 200 and resp.json()["retest_outcome"] == "VERIFIED"


def test_end_ts_is_independent_of_a_later_reevaluation(tmp_path) -> None:
    db = tmp_path / "e.sqlite3"
    res, row, current = _run(db, "corrected", ManualClock(start=START))
    later = ManualClock(start=START + timedelta(hours=2))
    repo = EvidenceRepository.open(str(db), clock=later)
    try:
        evaluate_and_persist(repo, later, res.execution_id)
        again = repo.get_execution(res.execution_id)
        history = VerdictHistoryWriter(repo.connection).history(res.execution_id)
    finally:
        repo.close()
    assert again == row  # evaluation never rewrites the execution row
    assert max(h.evaluation_time for h in history) == START + timedelta(hours=2)
    assert row.end_ts != START + timedelta(hours=2)


@pytest.mark.parametrize("impl", ["buggy", "corrected"])
def test_deterministic_across_runs_and_both_clock_backings(tmp_path, impl) -> None:
    def ends(make_clock) -> datetime:
        out = []
        for i in range(2):
            _, row, current = _run(tmp_path / f"{impl}{i}.sqlite3", impl, make_clock())
            assert row.start_ts <= row.end_ts <= current.evaluation_time
            out.append(row.end_ts)
        assert out[0] == out[1]
        return out[0]

    manual = ends(lambda: ManualClock(start=START))
    # factor ~0: logical time moves only through explicit advance(), so it is exact
    accelerated = ends(lambda: AcceleratedClock(factor=1e-9, start=START))
    assert manual == accelerated


def test_accelerated_default_factor_keeps_ordering(tmp_path) -> None:
    for i, impl in enumerate(("buggy", "corrected")):
        _, row, current = _run(
            tmp_path / f"a{i}.sqlite3", impl, AcceleratedClock(factor=1000.0, start=START)
        )
        assert row.start_ts <= row.end_ts <= current.evaluation_time


def test_slice_records_end_ts_for_both_roles(tmp_path) -> None:
    result = run_phantom_success_slice(tmp_path / "s.sqlite3", "manual")
    repo = open_repo(tmp_path / "s.sqlite3")
    try:
        for summary in (result.before, result.after):
            row = repo.get_execution(summary.execution_id)
            assert row is not None and row.end_ts is not None
            assert row.start_ts <= row.end_ts <= summary.current_verdict.evaluation_time
    finally:
        repo.close()


# -- repository: the single guarded completion write ------------------------------------


@pytest.fixture
def repo_exec(tmp_path):
    clock = ManualClock(start=START)
    repo = EvidenceRepository.open(str(tmp_path / "r.sqlite3"), clock=clock)
    contract = get_or_create_scenario_contract(repo, clock)
    eid = repo.insert_execution(contract.id, contract.version, "scn", "impl", True, START)
    yield repo, eid
    repo.close()


def _evidence_snapshot(repo: EvidenceRepository) -> dict[str, list[tuple]]:
    names = [
        r[0]
        for r in repo.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND name != 'execution'"
        )
    ]
    return {
        n: [tuple(r) for r in repo.connection.execute(f"SELECT * FROM {n} ORDER BY rowid")]
        for n in names
    }


def test_complete_execution_sets_end_once_and_touches_nothing_else(repo_exec) -> None:
    repo, eid = repo_exec
    from hauntgraph.models.evidence import ExecutionClaim

    repo.insert_claim(
        ExecutionClaim(
            execution_id=eid,
            reported_status="success",
            detail={},
            capture_ts=START,
            ingestion_seq=0,
            ingestion_ts=START,
        )
    )
    before_rows = _evidence_snapshot(repo)
    before = repo.get_execution(eid)
    assert before is not None and before.end_ts is None
    end = START + timedelta(seconds=3)
    done = repo.complete_execution(eid, end)
    assert done.end_ts == end
    assert done == replace(before, end_ts=end)
    assert _evidence_snapshot(repo) == before_rows  # every other row byte-identical


def test_second_completion_write_is_rejected_and_row_unchanged(repo_exec) -> None:
    repo, eid = repo_exec
    first = repo.complete_execution(eid, START + timedelta(seconds=1))
    with pytest.raises(ExecutionCompletionError, match="already completed"):
        repo.complete_execution(eid, START + timedelta(seconds=9))
    assert repo.get_execution(eid) == first


def test_completion_rejects_end_before_start_naive_and_unknown(repo_exec) -> None:
    repo, eid = repo_exec
    with pytest.raises(ExecutionCompletionError, match="precede"):
        repo.complete_execution(eid, START - timedelta(milliseconds=1))
    with pytest.raises(ExecutionCompletionError, match="timezone"):
        repo.complete_execution(eid, datetime(2025, 1, 1, 12, 0, 1))
    with pytest.raises(ExecutionCompletionError, match="not stored"):
        repo.complete_execution("exe_missing", START)
    row = repo.get_execution(eid)
    assert row is not None and row.end_ts is None
    assert repo.complete_execution(eid, START).end_ts == START  # end == start is allowed


def test_completion_joins_write_transaction_and_rolls_back_with_it(repo_exec) -> None:
    repo, eid = repo_exec
    with pytest.raises(RuntimeError, match="later step failed"):
        with repo.write_transaction():
            repo.complete_execution(eid, START + timedelta(seconds=1))
            raise RuntimeError("later step failed")
    row = repo.get_execution(eid)
    assert row is not None and row.end_ts is None
