"""Task 11.2: concurrency example tests over REAL file-backed SQLite databases.

Every worker thread owns its own ``EvidenceRepository`` (its own connection) on one
database file under ``tmp_path``; threads start together on a barrier and are joined
with a bounded timeout. Nothing is mocked except two deliberate *interleaving seams*
(``VerdictHistoryWriter`` / ``find_equivalent_finding`` subclasses that wait on a
barrier or event before delegating to the real implementation), used to force one
specific schedule deterministically instead of hoping a race shows up.

Existing coverage this complements (not duplicated): ``test_ingestion_atomicity``
(2 writers, observations only), ``test_repository`` (2 writers), ``test_properties_*``
(single-threaded matrices).
"""

from __future__ import annotations

import sqlite3
import threading

import pytest
from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.alignment import derive_claim_alignment, select_latest_alignment
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.orchestration import evaluation as evaluation_module
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.store.repository import EvidenceRepository, FixtureClassificationError

from tests.edge_support import (
    T0,
    VERDICT_TABLES,
    WINDOW_MS,
    allocated_seqs,
    assert_prefix,
    claim,
    committed_counter,
    count_rows,
    dump_tables,
    make_file_world,
    ms,
    no_leaks,  # noqa: F401  (fixture)
    open_repo,
    plain_observation,
    run_threads,
    tool,
)
from tests.trusted_fixtures import evaluate_trusted, trusted_observation

pytestmark = pytest.mark.usefixtures("no_leaks")

_ALLOCATIONS_UP_TO = (
    "SELECT COUNT(*) FROM ("
    "SELECT ingestion_seq s FROM observation UNION ALL "
    "SELECT ingestion_seq FROM tool_invocation UNION ALL "
    "SELECT ingestion_seq FROM execution_claim UNION ALL "
    "SELECT superseded_at_seq FROM observation WHERE superseded_at_seq IS NOT NULL"
    ") WHERE s <= ?"
)


# -- 1. concurrent ingestion mixed with supersession -------------------------


def test_concurrent_mixed_ingestion_and_supersession_seqs_unique_gapless(tmp_path) -> None:
    """N writers on N connections: committed seqs are unique and gapless, each seq is
    covered by the cutoff once its write returned, no error escapes, and a polling
    reader never sees a cutoff with a missing lower seq."""
    w = make_file_world(tmp_path)
    xid, cond_id = w.execution_id, w.condition.id
    writers, rounds = 4, 5

    seed = open_repo(w.path)
    seeds = [seed.insert_observation(plain_observation(xid, cond_id)).id for _ in range(writers)]
    seed.close()

    writers_left = [writers]
    lock = threading.Lock()
    all_done = threading.Event()
    polled: list[tuple[int, int]] = []

    def writer(i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        seen: list[tuple[int, int]] = []  # (seq, cutoff read right after the write returned)
        try:
            start.wait()
            for r in range(rounds):
                for stored in (
                    repo.insert_observation(plain_observation(xid, cond_id)),
                    repo.insert_claim(claim(xid)),
                    repo.insert_tool_invocation(tool(xid, attempt=r + 1)),
                ):
                    seen.append((stored.ingestion_seq, repo.committed_seq_cutoff()))
                if r == 2:  # mixed in: supersede this writer's seed observation
                    seen.append((repo.supersede_observation(seeds[i]), repo.committed_seq_cutoff()))
            return seen
        finally:
            repo.close()
            with lock:
                writers_left[0] -= 1
                if writers_left[0] == 0:
                    all_done.set()

    def reader(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        try:
            start.wait()
            while True:
                finished = all_done.is_set()  # sampled first: one final pass after the writers
                cutoff = repo.committed_seq_cutoff()
                (backed,) = repo.connection.execute(_ALLOCATIONS_UP_TO, (cutoff,)).fetchone()
                polled.append((cutoff, int(backed)))
                if finished:
                    return
                all_done.wait(0.001)  # polling pause, not synchronisation
        finally:
            repo.close()

    results, errors = run_threads([writer] * writers + [reader])
    assert errors == [], f"errors escaped (busy_timeout should serialise writers): {errors!r}"

    expected_total = writers + writers * rounds * 3 + writers  # seeds + 3/round + supersessions
    assert committed_counter(w.path) == expected_total
    assert allocated_seqs(w.path) == list(range(1, expected_total + 1))  # unique, gapless
    for seen in results[:writers]:
        assert all(seq <= cutoff for seq, cutoff in seen)
        assert [s for s, _ in seen] == sorted(s for s, _ in seen)  # per-thread increasing
    assert polled and polled[-1][0] == expected_total
    assert all(backed == cutoff for cutoff, backed in polled), "cutoff exposed a missing seq"
    assert [c for c, _ in polled] == sorted(c for c, _ in polled)  # cutoff never decreases


# -- 2. reader/writer as-of isolation ----------------------------------------


def test_pinned_asof_stage1_result_never_changes_while_writer_ingests(tmp_path) -> None:
    """A reader pinned at (evaluation_time, seq_cutoff) gets the SAME Stage-1 result on
    every poll while a writer ingests later positives/negatives and supersedes earlier
    evidence; the live result at a fresh cutoff does change (the writer was effective)."""
    w = make_file_world(tmp_path)
    xid, cond = w.execution_id, w.condition
    expiry = T0 + ms(WINDOW_MS)
    pinned_now = T0 + ms(2000)

    setup = open_repo(w.path)
    prov = trusted_observation(setup, xid, cond, "provisional_negative", T0 + ms(500))
    pinned_cutoff = setup.committed_seq_cutoff()
    setup.close()

    def stage1(repo: EvidenceRepository, now, cutoff):
        return evaluate_trusted(
            repo,
            cond,
            repo.list_observations(xid),
            now,
            cutoff,
            expiry,
            status_as_of=repository_status_as_of(repo),
        ).result

    writer_done = threading.Event()

    def writer(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        try:
            start.wait()
            trusted_observation(repo, xid, cond, "positive", T0 + ms(1500), snapshot_id="s2")
            repo.supersede_observation(prov.id)
            trusted_observation(repo, xid, cond, "authoritative_negative", T0 + ms(WINDOW_MS))
            late_pos = trusted_observation(
                repo, xid, cond, "positive", T0 + ms(1800), snapshot_id="s3"
            )
            repo.supersede_observation(late_pos.id)
        finally:
            repo.close()
            writer_done.set()

    def reader(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        seen: list[str] = []
        try:
            start.wait()
            while True:
                finished = writer_done.is_set()
                seen.append(stage1(repo, pinned_now, pinned_cutoff))
                if finished:
                    return seen
        finally:
            repo.close()

    results, errors = run_threads([writer, reader])
    assert errors == []
    seen = results[1]
    assert len(seen) >= 2 and set(seen) == {"PENDING"}

    live = open_repo(w.path)
    try:
        assert stage1(live, pinned_now, pinned_cutoff) == "PENDING"  # still, after the writes
        assert stage1(live, pinned_now, live.committed_seq_cutoff()) == "SATISFIED"
        # Persisting the pinned evaluation is idempotent: one row, then no new rows.
        clock = ManualClock(start=T0)
        first = evaluate_and_persist(
            live, clock, xid, evaluation_time=pinned_now, seq_cutoff=pinned_cutoff
        )
        again = evaluate_and_persist(
            live, clock, xid, evaluation_time=pinned_now, seq_cutoff=pinned_cutoff
        )
        assert first.verdict == again.verdict == "PENDING"
        assert first.new_verdict_row and not again.new_verdict_row
    finally:
        live.close()


# -- 5. current verdict / alignment consistency under concurrency -------------


def _alignment_world(tmp_path, *, with_positive: bool = True):
    """File DB with one success claim and (optionally) one in-window trusted positive."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        repo.insert_claim(claim(w.execution_id, "success"))
        c_claim = repo.committed_seq_cutoff()
        if with_positive:
            trusted_observation(repo, w.execution_id, w.condition, "positive", T0 + ms(500))
        c_pos = repo.committed_seq_cutoff()
    finally:
        repo.close()
    return w, c_claim, c_pos


def _assert_current_alignment_follows_current_verdict(path: str, xid: str) -> None:
    repo = open_repo(path)
    try:
        history = VerdictHistoryWriter(repo.connection).history(xid)
        current = select_current(history)
        latest = select_latest_alignment(repo.list_alignments(xid))
        assert current is not None and latest is not None
        expected = derive_claim_alignment(current.verdict, repo.list_claims(xid), execution_id=xid)
        assert latest.alignment == expected.alignment
    finally:
        repo.close()


def test_two_thread_evaluations_at_different_cutoffs_keep_alignment_consistent(tmp_path) -> None:
    """Two threads evaluate DISJOINT (evaluation_time, seq_cutoff) pairs on separate
    connections. Afterwards: one row per pair, earlier history rows byte-identical,
    and the persisted current alignment equals derive(current verdict, claims)."""
    w, c_claim, c_pos = _alignment_world(tmp_path)
    xid = w.execution_id
    seed_repo = open_repo(w.path)
    evaluate_and_persist(seed_repo, ManualClock(start=T0), xid, evaluation_time=T0, seq_cutoff=0)
    seed_repo.close()
    before = dump_tables(w.path, VERDICT_TABLES)

    pairs = [(1000, c_pos), (6000, c_pos), (500, c_claim), (2000, c_claim), (0, c_pos), (3000, 1)]
    mine, theirs = pairs[0::2], pairs[1::2]

    def make_worker(my_pairs):
        def worker(_i: int, start: threading.Barrier):
            repo = open_repo(w.path)
            try:
                start.wait()
                return [
                    evaluate_and_persist(
                        repo, ManualClock(start=T0), xid, evaluation_time=T0 + ms(t), seq_cutoff=c
                    ).verdict
                    for t, c in my_pairs
                ]
            finally:
                repo.close()

        return worker

    _, errors = run_threads([make_worker(mine), make_worker(theirs)])
    assert errors == []
    after = dump_tables(w.path, VERDICT_TABLES)
    for table in VERDICT_TABLES:
        assert_prefix(before[table], after[table])
    assert len(after["outcome_verdict"]) == 1 + len(pairs)  # one row per distinct pair
    _assert_current_alignment_follows_current_verdict(w.path, xid)


def _gate_timeout() -> float:
    """How long a forced-schedule gate is held. With atomic evaluation the gate is
    EXPECTED to time out (the peer is blocked on the writer lock), and the holder keeps
    the writer lock meanwhile. Must stay well under busy_timeout (5 s) / 2."""
    return 1.0


def test_same_cutoff_evaluation_in_two_threads_is_idempotent(tmp_path, monkeypatch) -> None:
    """Invariant (evaluation.py docstring): re-running at the same (execution,
    evaluation_time, seq_cutoff) adds no verdict row, no alignment row and no finding.

    Two threads on separate connections run the SAME evaluation. The schedule is forced
    so both have already passed the 'does an equivalent row exist?' check before either
    writes (barriers in front of the real append_verdict / find_equivalent_finding).
    """
    w, _, c_pos = _alignment_world(tmp_path)
    xid = w.execution_id
    gate_verdict = threading.Barrier(2, timeout=_gate_timeout())
    gate_finding = threading.Barrier(2, timeout=_gate_timeout())

    def wait(gate: threading.Barrier) -> None:
        try:
            gate.wait()
        except threading.BrokenBarrierError:  # a serialised implementation never meets here
            pass

    class GatedWriter(VerdictHistoryWriter):
        def append_verdict(self, *args, **kwargs):
            wait(gate_verdict)
            return super().append_verdict(*args, **kwargs)

    class GatedRepo(EvidenceRepository):
        def find_equivalent_finding(self, finding):
            found = super().find_equivalent_finding(finding)
            wait(gate_finding)
            return found

    monkeypatch.setattr(evaluation_module, "VerdictHistoryWriter", GatedWriter)

    def worker(_i: int, start: threading.Barrier):
        repo = GatedRepo.open(w.path, clock=ManualClock(start=T0))
        try:
            start.wait()
            return evaluate_and_persist(
                repo, repo._clock, xid, evaluation_time=T0 + ms(1000), seq_cutoff=c_pos
            ).verdict
        finally:
            repo.close()

    results, errors = run_threads([worker, worker])
    assert errors == []
    assert results == ["VERIFIED", "VERIFIED"]
    support = count_support_findings(w.path)
    counts = {
        "outcome_verdict": count_rows(w.path, "outcome_verdict"),
        "claim_alignment": count_rows(w.path, "claim_alignment"),
        "support_findings": support,
    }
    assert counts == {"outcome_verdict": 1, "claim_alignment": 1, "support_findings": 1}, counts


def count_support_findings(path: str) -> int:
    conn = sqlite3.connect(path)
    try:
        (n,) = conn.execute(
            "SELECT COUNT(*) FROM verification_finding WHERE kind = 'support'"
        ).fetchone()
        return int(n)
    finally:
        conn.close()


def test_stale_alignment_write_cannot_override_newer_current_verdict(tmp_path, monkeypatch) -> None:
    """Invariant: the persisted current alignment follows the CURRENT verdict, whatever
    the interleaving. Thread A evaluates an OLDER time (PENDING -> NOT_ASSESSABLE) and is
    paused right before it appends its alignment; thread B then completes a NEWER
    evaluation (VERIFIED -> MATCH). When A resumes, the latest alignment must still be
    MATCH (derived from the current verdict VERIFIED), not A's stale NOT_ASSESSABLE."""
    w, c_claim, c_pos = _alignment_world(tmp_path)
    xid = w.execution_id
    a_at_gate, b_done = threading.Event(), threading.Event()
    role = threading.local()

    class PausingWriter(VerdictHistoryWriter):
        def append_alignment(self, execution_id, alignment):
            if getattr(role, "name", None) == "A":
                a_at_gate.set()
                b_done.wait(_gate_timeout())
            return super().append_alignment(execution_id, alignment)

    monkeypatch.setattr(evaluation_module, "VerdictHistoryWriter", PausingWriter)

    def eval_at(offset_ms: int, cutoff: int):
        repo = open_repo(w.path)
        try:
            return evaluate_and_persist(
                repo,
                ManualClock(start=T0),
                xid,
                evaluation_time=T0 + ms(offset_ms),
                seq_cutoff=cutoff,
            )
        finally:
            repo.close()

    def thread_a(_i: int, start: threading.Barrier):
        role.name = "A"
        start.wait()
        return eval_at(0, c_claim).verdict  # older evaluation_time, claim only -> PENDING

    def thread_b(_i: int, start: threading.Barrier):
        role.name = "B"
        start.wait()
        a_at_gate.wait(_gate_timeout())
        try:
            return eval_at(1000, c_pos).verdict  # newer evaluation_time, positive -> VERIFIED
        finally:
            b_done.set()

    results, errors = run_threads([thread_a, thread_b])
    assert errors == []
    assert results == ["PENDING", "VERIFIED"]
    _assert_current_alignment_follows_current_verdict(w.path, xid)


# -- 6. fixture classification under concurrency ------------------------------


def test_concurrent_fixture_mismatch_inserts_rejected_without_seq_gaps(tmp_path) -> None:
    """Fixture-mismatched observations from concurrent threads are all rejected before
    any seq is allocated: valid inserts interleaved with them stay gapless."""
    w = make_file_world(tmp_path, is_fixture=True)
    xid, cond_id = w.execution_id, w.condition.id
    threads, per_thread = 4, 4

    def worker(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        rejected, accepted = 0, []
        try:
            start.wait()
            for _ in range(per_thread):
                with pytest.raises(FixtureClassificationError):
                    repo.insert_observation(plain_observation(xid, cond_id, is_fixture=False))
                rejected += 1
                accepted.append(repo.insert_observation(plain_observation(xid, cond_id)))
            return rejected, accepted
        finally:
            repo.close()

    results, errors = run_threads([worker] * threads)
    assert errors == []
    assert sum(r for r, _ in results) == threads * per_thread
    stored = [o for _, accepted in results for o in accepted]
    assert all(o.is_fixture is True for o in stored)
    total = threads * per_thread
    assert allocated_seqs(w.path) == list(range(1, total + 1))
    assert committed_counter(w.path) == total
    assert count_rows(w.path, "observation") == total
