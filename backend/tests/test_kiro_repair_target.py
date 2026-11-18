"""Regression coverage for the repaired ``kiro_repair_target`` implementation (Task 17.2).

These tests deliberately assert the repaired target's verdict AFTER the Wave 17 repair
(the original file reported success without inspecting the attempt and ended in
VIOLATION + OVERCLAIM). They run the real Phantom_Success scenario through the real
orchestration entrypoint (``run_single_implementation``) into a temp evidence DB; the
verdict and alignment come from the real independent checker, Stage 1 evaluation and
aggregation, never from the agent's claim.

Scope honesty: ``KiroRepairTargetAgent`` does NOT implement ``CorrectedPersistAgent``'s
logical backoff, its deadline check or its agent-side self-check. It has no clock and no
report-database dependency, and its constructor takes no arguments.

Execution ``end_ts`` is recorded at completion (Task 13.4); only ``start_ts <= end_ts`` is
asserted here, not exact values.
"""

from __future__ import annotations

import inspect
from functools import partial
from pathlib import Path

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab import PERSIST_TOOL_NAME
from hauntgraph.faultlab.agent import TaskDefinition, ToolRegistry
from hauntgraph.faultlab.fault import AttemptResult, SeededFaultPolicy
from hauntgraph.faultlab.impl_kiro_repair_target import MAX_ATTEMPTS, KiroRepairTargetAgent
from hauntgraph.orchestration import single_run
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.orchestration.single_run import (
    get_or_create_scenario_contract,
    run_single_implementation,
)
from hauntgraph.store.repository import EvidenceRepository


def _run_and_read(db: Path):
    clock = ManualClock(start=LOGICAL_START)
    repo = EvidenceRepository.open(str(db), clock=clock)
    try:
        contract = get_or_create_scenario_contract(repo, clock)
        res = run_single_implementation(
            repo, clock, contract, "kiro_repair_target", seed=1234, fault_enabled=True
        )
        eid = res.execution_id
        current = select_current(VerdictHistoryWriter(repo.connection).history(eid))
        assert current is not None
        row = repo.get_execution(eid)
        assert row is not None
        return {
            "row": row,
            "verdict": current.verdict,
            "alignments": repo.list_alignments(eid),
            "invocations": repo.list_tool_invocations(eid),
            "claims": repo.list_claims(eid),
            "observations": repo.list_observations(eid),
            "findings": repo.list_findings(eid),
        }
    finally:
        repo.close()


def test_seeded_first_attempt_rolls_back_and_retry_commits(tmp_path: Path) -> None:
    out = _run_and_read(tmp_path / "e.sqlite3")
    attempts = [(t.attempt_number, t.outcome) for t in out["invocations"]]
    assert attempts == [(1, "rolled_back"), (2, "committed")]
    (claim,) = out["claims"]
    assert claim.reported_status == "success"
    assert claim.detail["detail"] == "persisted on attempt 2"
    assert out["row"].start_ts <= out["row"].end_ts

    assert out["verdict"] == "VERIFIED"
    assert out["alignments"][-1].alignment == "MATCH"
    positives = [o for o in out["observations"] if o.observation_type == "positive"]
    assert positives and all(o.payload["row_count"] >= 1 for o in positives)
    positive_ids = {o.id for o in positives}
    assert any(positive_ids & set(f.observation_ids) for f in out["findings"])


def test_all_attempts_failing_reports_truthful_failure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        single_run, "SeededFaultPolicy", partial(SeededFaultPolicy, fault_every_attempt=True)
    )
    out = _run_and_read(tmp_path / "e.sqlite3")
    assert [(t.attempt_number, t.outcome) for t in out["invocations"]] == [
        (i, "rolled_back") for i in range(1, MAX_ATTEMPTS + 1)
    ]
    assert MAX_ATTEMPTS == 3
    (claim,) = out["claims"]
    assert claim.reported_status == "failure"
    assert claim.detail["detail"] == "persistence failed after 3 attempts"
    assert out["row"].start_ts <= out["row"].end_ts

    # verdict from the independent checker (no committed row); failure + VIOLATION -> MATCH
    assert out["verdict"] == "VIOLATION"
    assert out["alignments"][-1].alignment == "MATCH"
    assert not [o for o in out["observations"] if o.observation_type == "positive"]


def _task() -> TaskDefinition:
    return TaskDefinition("t", PERSIST_TOOL_NAME, {"content": "x"})


def test_tool_exception_is_failure_never_success() -> None:
    def boom(payload):
        raise ValueError("nope")

    result = KiroRepairTargetAgent().run(_task(), ToolRegistry({PERSIST_TOOL_NAME: boom}))
    assert result.reported_success is False
    assert result.detail == "tool raised ValueError"


def test_tool_return_without_committed_counts_as_failed_attempt() -> None:
    calls: list[int] = []

    def no_committed(payload):
        calls.append(payload["attempt_number"])
        return object()  # lacks `committed`

    result = KiroRepairTargetAgent().run(_task(), ToolRegistry({PERSIST_TOOL_NAME: no_committed}))
    assert calls == [1, 2, 3]
    assert result.reported_success is False
    assert result.detail == "persistence failed after 3 attempts"


def test_committed_must_be_literally_true_to_report_success() -> None:
    class Truthy:
        committed = 1  # truthy but not True

    result = KiroRepairTargetAgent().run(
        _task(), ToolRegistry({PERSIST_TOOL_NAME: lambda payload: Truthy()})
    )
    assert result.reported_success is False


def test_agent_has_no_clock_or_db_dependency() -> None:
    assert list(inspect.signature(KiroRepairTargetAgent).parameters) == []
    agent = KiroRepairTargetAgent()
    assert vars(agent) == {}
    assert AttemptResult  # the tool contract the agent relies on (``committed``)
    with pytest.raises(TypeError):
        KiroRepairTargetAgent(object())  # type: ignore[call-arg]
