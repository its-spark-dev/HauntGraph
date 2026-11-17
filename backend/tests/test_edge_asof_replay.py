"""Task 11.2: historical as-of replay and supersession, persisted end to end.

Scenario tests at the ``evaluate_and_persist`` boundary over real file-backed SQLite
databases, with the REAL independent checker reading a REAL isolated report DB where a
checker-authored observation is the point (late ingest, late capture).

Where the neighbours live (so nothing here duplicates them):

* ``test_condition_decision_table.py`` (``test_row_late_ingested_in_window_positive_*`` and
  ``test_row_late_captured_positive_*``) asserts the Stage-1 RESULT only. The tests
  below assert what is PERSISTED: verdict rows preserved, a counting row appended,
  alignment history and findings.
* ``test_committed_cutoff_supersession.py`` covers the cutoff covering a boundary and a
  failed supersession; ``test_supersession.py`` covers status as-of. The error-path
  matrix (unknown / repeated / 'absent' then 'superseded' / 'active') is new here.
"""

from __future__ import annotations

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.orchestration.evaluation import evaluate_and_persist

from tests.edge_support import (
    T0,
    VERDICT_TABLES,
    WINDOW_MS,
    assert_prefix,
    claim,
    committed_counter,
    dump_tables,
    make_file_world,
    ms,
    no_leaks,  # noqa: F401  (fixture)
    open_repo,
    plain_observation,
)
from tests.trusted_fixtures import trusted_observation

pytestmark = pytest.mark.usefixtures("no_leaks")


def _checker_env(tmp_path):
    """(world, report db, clock, repo, checker) with an execution window starting at T0."""
    w = make_file_world(tmp_path)
    db = RunReportDB.create()
    clock = ManualClock(start=T0)
    repo = open_repo(w.path, clock)
    checker = IndependentChecker(
        db=db, repo=repo, clock=clock, condition=w.condition, contract_version="1"
    )
    return w, db, clock, repo, checker


def _commit_row_and_check(w, db, clock, repo, checker):
    """A committed report row, then one real independent read of it."""
    res = execute_persistence_attempt(
        db=db,
        repo=repo,
        execution_id=w.execution_id,
        attempt_number=1,
        policy=SeededFaultPolicy(enabled=False),
        clock=clock,
    )
    assert res.committed
    return checker.check(execution_id=w.execution_id, window_start=T0, window_ms=WINDOW_MS)


def _history(repo, xid):
    return VerdictHistoryWriter(repo.connection).history(xid)


# -- 3a. late-ingested in-window evidence ------------------------------------


def test_asof_reassessment_in_window_late_ingest(tmp_path) -> None:
    """Task 11.2 completion check. A positive CAPTURED inside the window but INGESTED after
    an earlier verdict is invisible at the earlier cutoff (replay keeps PENDING and adds
    nothing); a later reassessment appends a counting VERIFIED row; the earlier verdict
    row is preserved byte for byte; alignment history follows."""
    w, db, clock, repo, checker = _checker_env(tmp_path)
    xid = w.execution_id
    try:
        repo.insert_claim(claim(xid, "success"))
        clock.advance(1000)
        old_now, old_cutoff = clock.now(), repo.committed_seq_cutoff()

        first = evaluate_and_persist(repo, clock, xid)
        assert (first.verdict, first.alignment) == ("PENDING", "NOT_ASSESSABLE")
        assert (first.evaluation_time, first.seq_cutoff) == (old_now, old_cutoff)

        late = _commit_row_and_check(w, db, clock, repo, checker)
        assert late.observation_type == "positive"
        assert late.capture_ts == old_now <= T0 + ms(WINDOW_MS)  # captured in-window
        assert late.ingestion_seq > old_cutoff  # ...ingested after the earlier verdict
        before = dump_tables(w.path, VERDICT_TABLES)

        replay = evaluate_and_persist(
            repo, clock, xid, evaluation_time=old_now, seq_cutoff=old_cutoff
        )
        assert replay.verdict == "PENDING"
        assert not replay.new_verdict_row and not replay.new_alignment_row
        assert dump_tables(w.path, VERDICT_TABLES) == before  # invisible at the old cutoff

        clock.advance(500)
        reassess = evaluate_and_persist(repo, clock, xid)
        assert reassess.new_verdict_row and reassess.verdict == "VERIFIED"
        assert reassess.seq_cutoff >= late.ingestion_seq
        assert reassess.per_condition == {w.condition.id: "SATISFIED"}

        history = _history(repo, xid)
        assert [v.verdict for v in history] == ["PENDING", "VERIFIED"]
        after = dump_tables(w.path, VERDICT_TABLES)
        assert_prefix(before["outcome_verdict"], after["outcome_verdict"])  # earlier row preserved
        assert_prefix(before["claim_alignment"], after["claim_alignment"])
        assert select_current(history).id == reassess.verdict_record.id
        assert [a.alignment for a in repo.list_alignments(xid)] == ["NOT_ASSESSABLE", "MATCH"]
        support = [f for f in repo.list_findings(xid) if f.kind == "support"]
        assert [f.observation_ids for f in support] == [[late.id]]  # the counting evidence

        # Replaying the earlier evaluation again changes nothing, current stays VERIFIED.
        evaluate_and_persist(repo, clock, xid, evaluation_time=old_now, seq_cutoff=old_cutoff)
        assert select_current(_history(repo, xid)).verdict == "VERIFIED"
        assert len(_history(repo, xid)) == 2
    finally:
        repo.close()
        db.teardown()


# -- 3b. late-captured evidence ----------------------------------------------


def test_late_capture_never_counts(tmp_path) -> None:
    """Task 11.2 completion check. A positive CAPTURED after window expiry never satisfies
    the condition: not now, not at any later time or cutoff, never as a support finding,
    and the claim can never reach MATCH on it. Seen from an earlier evaluation time it is
    future-captured (PENDING)."""
    w, db, clock, repo, checker = _checker_env(tmp_path)
    xid = w.execution_id
    try:
        repo.insert_claim(claim(xid, "success"))
        clock.advance(WINDOW_MS + 1)  # one logical ms past expiry
        late = _commit_row_and_check(w, db, clock, repo, checker)
        assert late.observation_type == "positive"
        assert late.capture_ts == T0 + ms(WINDOW_MS + 1)

        outcomes = [evaluate_and_persist(repo, clock, xid)]
        clock.advance(60_000)
        outcomes.append(evaluate_and_persist(repo, clock, xid))
        outcomes.append(  # earlier evaluation time, latest cutoff: the late positive is "future"
            evaluate_and_persist(
                repo,
                clock,
                xid,
                evaluation_time=T0 + ms(1000),
                seq_cutoff=repo.committed_seq_cutoff(),
            )
        )
        assert [o.verdict for o in outcomes] == ["INCONCLUSIVE", "INCONCLUSIVE", "PENDING"]
        assert all(o.alignment == "NOT_ASSESSABLE" for o in outcomes)
        assert all(
            "SATISFIED" not in v.per_condition.values() and v.verdict != "VERIFIED"
            for v in _history(repo, xid)
        )
        assert "MATCH" not in [a.alignment for a in repo.list_alignments(xid)]
        referenced = {oid for f in repo.list_findings(xid) for oid in f.observation_ids}
        assert late.id not in referenced
        assert not [f for f in repo.list_findings(xid) if f.kind == "support"]
    finally:
        repo.close()
        db.teardown()


# -- 3c. supersession flips later evaluations, never earlier ones -------------


def test_supersession_of_satisfying_observation_flips_later_not_earlier(tmp_path) -> None:
    """Superseding the satisfying observation changes evaluations at the NEW cutoff only:
    the replay at the old cutoff still reads VERIFIED/MATCH, history rows are preserved,
    the current verdict and alignment follow the post-supersession evaluation, and the
    superseded observation is retained with its original ingestion_seq."""
    w = make_file_world(tmp_path)
    xid = w.execution_id
    repo = open_repo(w.path)
    clock = ManualClock(start=T0)
    try:
        repo.insert_claim(claim(xid, "success"))
        pos = trusted_observation(repo, xid, w.condition, "positive", T0 + ms(500))
        c1 = repo.committed_seq_cutoff()
        at = T0 + ms(1000)

        v1 = evaluate_and_persist(repo, clock, xid, evaluation_time=at, seq_cutoff=c1)
        assert (v1.verdict, v1.alignment) == ("VERIFIED", "MATCH")
        before = dump_tables(w.path, VERDICT_TABLES)

        boundary = repo.supersede_observation(pos.id)
        c2 = repo.committed_seq_cutoff()
        assert c2 == boundary > c1

        v2 = evaluate_and_persist(repo, clock, xid, evaluation_time=at, seq_cutoff=c2)
        assert v2.verdict == "PENDING" and v2.new_verdict_row  # nothing decisive remains
        assert (v2.current_verdict_record.id, v2.current_alignment) == (
            v2.verdict_record.id,
            "NOT_ASSESSABLE",
        )

        replay = evaluate_and_persist(repo, clock, xid, evaluation_time=at, seq_cutoff=c1)
        assert replay.verdict == "VERIFIED" and not replay.new_verdict_row

        after = dump_tables(w.path, VERDICT_TABLES)
        assert_prefix(before["outcome_verdict"], after["outcome_verdict"])
        assert len(after["outcome_verdict"]) == 2
        assert [a.alignment for a in repo.list_alignments(xid)] == ["MATCH", "NOT_ASSESSABLE"]
        stored = repo.get_observation(pos.id)
        assert stored.status == "superseded" and stored.ingestion_seq == pos.ingestion_seq
        assert stored.is_fixture is True and repo.provenance_verifier().verify(stored)
    finally:
        repo.close()


# -- 3d. supersede error paths ------------------------------------------------


def test_supersede_unknown_repeated_and_invalid_requests_allocate_no_boundary(tmp_path) -> None:
    """Documented outcomes (repository.supersede_observation): unknown id -> KeyError;
    already superseded (via 'superseded' or 'absent') -> ValueError; new_status='active'
    -> ValueError. None of them advances the counter, changes the stored boundary, or
    leaves an open transaction; the next valid allocation continues without a gap."""
    w = make_file_world(tmp_path)
    xid, cid = w.execution_id, w.condition.id
    repo = open_repo(w.path)
    try:
        a = repo.insert_observation(plain_observation(xid, cid))
        b = repo.insert_observation(plain_observation(xid, cid))
        boundary_a = repo.supersede_observation(a.id)
        baseline = committed_counter(w.path)
        assert baseline == boundary_a == 3

        def assert_nothing_allocated() -> None:
            assert committed_counter(w.path) == baseline
            assert not repo.connection.in_transaction
            row = repo.connection.execute(
                "SELECT status, superseded_at_seq FROM observation WHERE id = ?", (a.id,)
            ).fetchone()
            assert (row["status"], row["superseded_at_seq"]) == ("superseded", boundary_a)

        with pytest.raises(KeyError):
            repo.supersede_observation("obs_does_not_exist")
        assert_nothing_allocated()
        with pytest.raises(ValueError, match="already superseded"):
            repo.supersede_observation(a.id)  # supersede twice
        assert_nothing_allocated()
        with pytest.raises(ValueError, match="already superseded"):
            repo.supersede_observation(a.id, new_status="absent")  # superseded -> absent
        assert_nothing_allocated()
        with pytest.raises(ValueError, match="superseded' or 'absent'"):
            repo.supersede_observation(b.id, new_status="active")
        assert_nothing_allocated()
        with pytest.raises(KeyError):
            repo.observation_status_as_of("obs_does_not_exist", baseline)

        assert repo.supersede_observation(b.id, new_status="absent") == baseline + 1
        with pytest.raises(ValueError, match="already superseded"):
            repo.supersede_observation(b.id)  # 'absent' is terminal too
        assert committed_counter(w.path) == baseline + 1
        assert repo.observation_status_as_of(b.id, baseline + 1) == "absent"
    finally:
        repo.close()


def test_supersession_boundary_is_visible_from_a_second_connection(tmp_path) -> None:
    """A second connection sees the boundary as soon as supersede returns; its as-of
    reads split exactly at the boundary, so an evaluation pinned just before it still
    sees the observation active."""
    w = make_file_world(tmp_path)
    xid, cid = w.execution_id, w.condition.id
    writer, reader = open_repo(w.path), open_repo(w.path)
    try:
        obs = writer.insert_observation(plain_observation(xid, cid))
        assert reader.committed_seq_cutoff() == obs.ingestion_seq
        boundary = writer.supersede_observation(obs.id)
        assert reader.committed_seq_cutoff() == boundary == obs.ingestion_seq + 1
        assert reader.observation_status_as_of(obs.id, boundary) == "superseded"
        assert reader.observation_status_as_of(obs.id, boundary - 1) == "active"
        assert reader.get_observation(obs.id).status == "superseded"
        assert reader.get_observation(obs.id).ingestion_seq == obs.ingestion_seq
    finally:
        writer.close()
        reader.close()
