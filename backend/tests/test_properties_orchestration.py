"""Task 11.1 property tests: orchestration-level aggregation and history (P-D, P-E).

Invariants covered (real in-memory SQLite, ManualClock, trusted writer evidence):

* P-D  The verdict PERSISTED by ``evaluate_and_persist`` equals an independent
  max-by-precedence oracle over the REQUIRED conditions' per-condition results;
  the per-condition results equal both the scenario oracle and a direct Stage-1
  re-evaluation; optional conditions never change the verdict; a contract with
  no required condition is rejected at submission (store untouched) while
  ``aggregate`` on such a legacy input fails closed to INCONCLUSIVE.
  (The exhaustive 2-/3-condition precedence matrix lives in test_aggregation.py.)
* P-E  History immutability: earlier verdict/alignment/finding rows are
  byte-for-byte unchanged by any later evaluation; an immediate repeat at an
  identical (execution, evaluation_time, seq_cutoff) adds no verdict/alignment/
  finding row; a new cutoff appends at most one verdict row; findings are never
  duplicated; ``select_current`` picks the max by (evaluation_time, seq_cutoff, id).
"""

from __future__ import annotations

from datetime import datetime

import pytest
from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.contract_validation import (
    NO_REQUIRED_CONDITION_MESSAGE,
    ContractValidationError,
    persist_contract,
    validate_contract_submission,
)
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.engine.stage1 import ConditionEvaluation
from hauntgraph.models.contract import OutcomeContract
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given
from hypothesis import strategies as st

from tests.hypothesis_strategies import (
    T0,
    TABLES,
    EvalRun,
    Scenario,
    aggregate_oracle,
    build_world,
    contract_spec_st,
    expected_result,
    history_ops_st,
    make_condition,
    ms,
    prop_settings,
    stage1_at,
    write_scenario,
)

# ---------------------------------------------------------------------------
# P-D
# ---------------------------------------------------------------------------


# Feature: hauntgraph-core, Property 12: Aggregation follows the documented precedence
@prop_settings(100)
@given(spec=contract_spec_st(max_conditions=4))
def test_persisted_verdict_is_max_precedence_over_required_conditions(spec):
    conds, scenarios, offset = spec
    now = T0 + ms(offset)
    w = build_world(conds)
    for c, s in zip(conds, scenarios, strict=True):
        write_scenario(w, c, s, offset)

    out = evaluate_and_persist(w.repo, w.clock, w.execution_id, evaluation_time=now)

    expected_pc = {
        c.id: expected_result(s.kind, c.observation_window_ms, offset)
        for c, s in zip(conds, scenarios, strict=True)
    }
    observations = w.repo.list_observations(w.execution_id)
    direct = {c.id: stage1_at(w, c, observations, now, out.seq_cutoff).result for c in conds}
    persisted = VerdictHistoryWriter(w.repo.connection).current(w.execution_id).current
    assert persisted is not None
    # Per-condition results: scenario oracle == direct Stage 1 == persisted row.
    assert expected_pc == direct == persisted.per_condition == out.per_condition
    # Verdict: independent oracle over REQUIRED conditions only.
    assert persisted.verdict == out.verdict == aggregate_oracle(conds, expected_pc)

    # Optional conditions never change the verdict: blank their evidence entirely.
    w2 = build_world(conds)
    for c, s in zip(conds, scenarios, strict=True):
        write_scenario(w2, c, s if c.required else Scenario("none", 0), offset)
    out2 = evaluate_and_persist(w2.repo, w2.clock, w2.execution_id, evaluation_time=now)
    assert out2.verdict == out.verdict
    for c in conds:
        if c.required:
            assert out2.per_condition[c.id] == out.per_condition[c.id]


# Feature: hauntgraph-core, Property 12: Aggregation follows the documented precedence
@prop_settings(100)
@given(
    windows=st.lists(st.sampled_from((1000, 2000, 5000)), min_size=1, max_size=5),
    results=st.lists(
        st.sampled_from(("SATISFIED", "VIOLATION", "PENDING", "INCONCLUSIVE")),
        min_size=5,
        max_size=5,
    ),
)
def test_contract_without_required_condition_is_rejected_and_aggregates_inconclusive(
    windows, results
):
    conds = [make_condition(win, required=False) for win in windows]
    contract = OutcomeContract(name="all-optional", version="1", conditions=conds)

    with pytest.raises(ContractValidationError, match=NO_REQUIRED_CONDITION_MESSAGE):
        validate_contract_submission(contract)
    # Rejection leaves the Evidence_Store untouched (nothing partially written).
    repo = EvidenceRepository.open_memory()
    with pytest.raises(ContractValidationError):
        persist_contract(repo.connection, contract)
    for table in ("outcome_contract", "contract_condition"):
        (n,) = repo.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()  # noqa: S608
        assert n == 0

    # Legacy all-optional input: fail closed, per-condition results still reported.
    evals = [ConditionEvaluation(c.id, r) for c, r in zip(conds, results, strict=False)]
    agg = aggregate(conds, evals)
    assert agg.verdict == "INCONCLUSIVE"
    assert dict(agg.per_condition) == {e.condition_id: e.result for e in evals}

    # Adding ONE required condition makes the contract valid again.
    required = make_condition(1000, required=True)
    validate_contract_submission(
        OutcomeContract(name="mixed", version="1", conditions=[*conds, required])
    )


# ---------------------------------------------------------------------------
# P-E
# ---------------------------------------------------------------------------


def _finding_keys(repo: EvidenceRepository, xid: str) -> list[tuple]:
    return [
        (f.kind, f.condition_id, f.note, tuple(sorted(f.observation_ids)))
        for f in repo.list_findings(xid)
    ]


# Feature: hauntgraph-core, Property 9: Exactly one value from each outcome enum
# (history is append-only: design decision #3, verdict finality semantics)
@prop_settings(100)
@given(window=st.sampled_from((1000, 2000, 5000)), ops=history_ops_st)
def test_history_is_append_only_idempotent_and_current_is_max(window, ops):
    run = EvalRun(window)
    for op in ops:
        if op[0] != "eval":
            run.apply_state_op(op)
            continue
        _, off, which = op
        cutoff = run.pick_cutoff(which)
        before = run.rows()
        out = run.evaluate(off, cutoff)
        after = run.rows()
        for t in TABLES:  # earlier rows are byte-for-byte unchanged
            assert after[t][: len(before[t])] == before[t]
        added_verdicts = len(after["outcome_verdict"]) - len(before["outcome_verdict"])
        assert added_verdicts <= 1 and out.new_verdict_row == bool(added_verdicts)
        assert len(after["claim_alignment"]) - len(before["claim_alignment"]) <= 1
        assert out.new_alignment_row == (
            len(after["claim_alignment"]) > len(before["claim_alignment"])
        )
        keys = _finding_keys(run.repo, run.xid)
        assert len(keys) == len(set(keys))  # findings are never duplicated

        # Immediate repeat at the identical (execution, time, cutoff): nothing is added.
        again = run.evaluate(off, out.seq_cutoff)
        assert run.rows() == after
        assert not again.new_verdict_row and not again.new_alignment_row
        assert again.new_finding_ids == []
        assert again.verdict_record.id == out.verdict_record.id
        assert (again.verdict, again.per_condition) == (out.verdict, out.per_condition)

    # select_current == max by (evaluation_time, seq_cutoff, id) over the RAW rows.
    raw = run.repo.connection.execute(
        "SELECT id, evaluation_time, seq_cutoff FROM outcome_verdict "
        "WHERE execution_id = ? ORDER BY rowid",
        (run.xid,),
    ).fetchall()
    writer = VerdictHistoryWriter(run.repo.connection)
    result = writer.current(run.xid)
    if not raw:
        assert result.current is None and result.history == []
        return
    want = max(
        raw, key=lambda r: (datetime.fromisoformat(r["evaluation_time"]), r["seq_cutoff"], r["id"])
    )
    assert result.current is not None and result.current.id == want["id"]
    assert select_current(result.history) == result.current
    assert [r.id for r in result.history] == [r["id"] for r in raw]  # append order preserved
    # Selection is stable under history order (pure function of the set).
    assert select_current(list(reversed(result.history))) == result.current
