"""Task 11.1 property: repeating an OLDER evaluation must not add alignment rows (P-E).

Regression-pinned (fixed): ``evaluate_and_persist`` now derives the recorded alignment
from the CURRENT verdict, so repeating any earlier evaluation adds no verdict, alignment
or finding row. The minimal counterexample below stays pinned as an explicit @example.
"""

from __future__ import annotations

from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hypothesis import example, given
from hypothesis import strategies as st

from tests.hypothesis_strategies import (
    EvalRun,
    claims_st,
    eval_op,
    ingest_op,
    insert_claims,
    prop_settings,
    supersede_op,
    tick_op,
)


# Feature: hauntgraph-core, Property 9: Exactly one value from each outcome enum
# Pinned counterexample (formerly failing; Hypothesis, derandomized):
#   window=1000, claims=[("success", 0)],
#   ops = [eval(offset 0, current cutoff)        -> PENDING  / NOT_ASSESSABLE,
#          ingest trusted positive @0,
#          eval(offset 0, current cutoff)        -> VERIFIED / MATCH]
# then re-running the FIRST evaluation (same time, same cutoff) appends a third
# claim_alignment row (NOT_ASSESSABLE) after MATCH. No verdict row is added, so
# select_current still returns the VERIFIED row while select_latest_alignment now
# returns NOT_ASSESSABLE. Root cause hypothesis: orchestration/evaluation.py appends an
# alignment row whenever the freshly derived value differs from the LATEST-RECORDED row
# (ordered by recorded_at), while verdict "current" is ordered by (evaluation_time,
# seq_cutoff, id); an out-of-order/older repeat re-derives alignment from the OLD verdict.
# The claim set is fixed up front: alignment is derived from the CURRENT claims, so a claim
# inserted after an evaluation may legitimately add an alignment/conflicting_claims row on
# the next evaluation. With claims fixed, repeating any earlier evaluation must add nothing.
# The minimal counterexample is pinned as an explicit example so the failure is reproduced
# on every invocation (Hypothesis also draws literals from whichever modules are imported,
# so purely random discovery can vary with the set of collected test files).
@example(
    window=1000,
    ops=[("eval", 0, None), ("ingest", "positive", 0, "s1"), ("eval", 0, None)],
    claims=[("success", 0)],
)
@prop_settings(100)
@given(
    window=st.sampled_from((1000, 2000, 5000)),
    ops=st.lists(st.one_of(ingest_op, supersede_op, tick_op, eval_op), max_size=14),
    claims=claims_st,
)
def test_repeating_any_earlier_evaluation_adds_no_rows(window, ops, claims):
    run = EvalRun(window)
    insert_claims(run.w, claims)
    for op in ops:
        if op[0] == "eval":
            run.evaluate(op[1], run.pick_cutoff(op[2]))
        else:
            run.apply_state_op(op)
    before = run.rows()
    for when, cutoff in list(run.evaluations):
        evaluate_and_persist(
            run.repo, run.w.clock, run.xid, evaluation_time=when, seq_cutoff=cutoff
        )
        assert run.rows() == before
