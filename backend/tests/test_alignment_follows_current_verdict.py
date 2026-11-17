"""Regression: the recorded claim alignment follows the CURRENT verdict and the claims.

Bug: ``evaluate_and_persist`` derived alignment from the verdict of the evaluation it
had just run, so repeating an older evaluation appended an alignment row derived from an
old verdict, leaving ``select_current`` (VERIFIED) and ``select_latest_alignment``
(NOT_ASSESSABLE) in disagreement.
"""

from __future__ import annotations

from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.orchestration.evaluation import evaluate_and_persist

from tests.hypothesis_strategies import EvalRun, insert_claims


def _alignments(run: EvalRun) -> list[str]:
    return [a.alignment for a in run.repo.list_alignments(run.xid)]


def _kinds(run: EvalRun) -> list[str]:
    return [f.kind for f in run.repo.list_findings(run.xid)]


def _current(run: EvalRun):
    return select_current(VerdictHistoryWriter(run.repo.connection, run.w.clock).history(run.xid))


def _agree(run: EvalRun):
    cur = _current(run)
    latest = select_latest_alignment(run.repo.list_alignments(run.xid))
    assert cur is not None and latest is not None
    return cur, latest


def test_minimal_counterexample_repeat_adds_nothing() -> None:
    run = EvalRun(1000)
    insert_claims(run.w, [("success", 0)])
    c0 = run.repo.committed_seq_cutoff()
    first = run.evaluate(0, c0)
    assert (first.verdict, first.alignment) == ("PENDING", "NOT_ASSESSABLE")
    run.apply_state_op(("ingest", "positive", 0, "s1"))
    c1 = run.repo.committed_seq_cutoff()
    second = run.evaluate(0, c1)
    assert (second.verdict, second.alignment) == ("VERIFIED", "MATCH")
    before = run.rows()
    assert _alignments(run) == ["NOT_ASSESSABLE", "MATCH"]

    again = run.evaluate(0, c0)  # repeat the FIRST evaluation
    assert run.rows() == before
    assert not again.new_verdict_row and not again.new_alignment_row
    assert again.new_finding_ids == []
    # Own verdict is reported; the current verdict/alignment are exposed alongside.
    assert again.verdict == "PENDING"
    assert again.current_verdict_record.verdict == "VERIFIED"
    assert again.current_alignment == "MATCH" == again.alignment_record.alignment
    cur, latest = _agree(run)
    assert (cur.verdict, latest.alignment) == ("VERIFIED", "MATCH")


def test_new_current_verdict_appends_one_alignment_row_when_changed() -> None:
    run = EvalRun(1000)
    insert_claims(run.w, [("success", 0)])
    run.evaluate(0, run.repo.committed_seq_cutoff())
    run.apply_state_op(("ingest", "positive", 0, "s1"))
    out = run.evaluate(0, run.repo.committed_seq_cutoff())
    assert out.new_verdict_row and out.new_alignment_row
    assert _alignments(run) == ["NOT_ASSESSABLE", "MATCH"]
    # A newer verdict with an unchanged derived alignment appends no alignment row.
    out2 = run.evaluate(500, run.repo.committed_seq_cutoff())
    assert out2.new_verdict_row and not out2.new_alignment_row
    assert _alignments(run) == ["NOT_ASSESSABLE", "MATCH"]


def test_claim_change_at_same_evaluation_updates_alignment_once() -> None:
    run = EvalRun(1000)
    insert_claims(run.w, [("success", 0)])
    run.apply_state_op(("ingest", "authoritative_negative", 0, "s1"))
    cutoff = run.repo.committed_seq_cutoff()
    out = run.evaluate(0, cutoff)
    assert (out.verdict, out.alignment) == ("VIOLATION", "OVERCLAIM")

    insert_claims(run.w, [("failure", 0)])
    verdict_rows = len(run.rows()["outcome_verdict"])
    changed = run.evaluate(0, cutoff)  # same (time, cutoff): verdict row dedupes
    assert not changed.new_verdict_row and changed.new_alignment_row
    assert len(run.rows()["outcome_verdict"]) == verdict_rows
    assert _alignments(run) == ["OVERCLAIM", "NOT_ASSESSABLE"]
    assert _kinds(run).count("conflicting_claims") == 1

    before = run.rows()
    for _ in range(2):
        run.evaluate(0, cutoff)
        assert run.rows() == before
    assert _kinds(run).count("conflicting_claims") == 1


def test_first_time_older_evaluation_keeps_current_verdict_and_alignment() -> None:
    run = EvalRun(1000)
    insert_claims(run.w, [("success", 0)])
    run.apply_state_op(("ingest", "positive", 500, "s1"))
    cutoff = run.repo.committed_seq_cutoff()
    newer = run.evaluate(2000, cutoff)
    assert (newer.verdict, newer.alignment) == ("VERIFIED", "MATCH")
    alignments_before = run.rows()["claim_alignment"]
    verdicts_before = len(run.rows()["outcome_verdict"])

    older = run.evaluate(0, cutoff)  # PENDING, first time, older evaluation_time
    assert older.verdict == "PENDING" and older.new_verdict_row
    assert len(run.rows()["outcome_verdict"]) == verdicts_before + 1
    assert run.rows()["claim_alignment"] == alignments_before
    assert not older.new_alignment_row
    assert older.current_verdict_record.id == newer.verdict_record.id
    assert older.current_alignment == "MATCH"
    cur, latest = _agree(run)
    assert (cur.verdict, latest.alignment) == ("VERIFIED", "MATCH")


def test_single_evaluation_behaviour_unchanged() -> None:
    run = EvalRun(1000)
    insert_claims(run.w, [("success", 0)])
    run.apply_state_op(("ingest", "positive", 0, "s1"))
    out = run.evaluate(0, run.repo.committed_seq_cutoff())
    assert (out.verdict, out.alignment, out.current_alignment) == ("VERIFIED", "MATCH", "MATCH")
    assert out.new_verdict_row and out.new_alignment_row
    assert out.current_verdict_record.id == out.verdict_record.id
    assert len(run.rows()["outcome_verdict"]) == len(run.rows()["claim_alignment"]) == 1
    # direct import keeps evaluate_and_persist usable without the harness
    again = evaluate_and_persist(
        run.repo,
        run.w.clock,
        run.xid,
        evaluation_time=out.evaluation_time,
        seq_cutoff=out.seq_cutoff,
    )
    assert not again.new_verdict_row and not again.new_alignment_row
