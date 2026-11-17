"""Atomic, serialised persistence of one evaluation under real concurrency.

``evaluate_and_persist`` persists one evaluation in ONE ``BEGIN IMMEDIATE`` transaction,
so evaluators on separate connections of one database file are serialised by SQLite's
writer lock. These stress tests use REAL file-backed SQLite and one repository (one
connection) per thread; nothing is mocked.
"""

from __future__ import annotations

import random
import sqlite3
import threading

import pytest
from hauntgraph.engine.alignment import derive_claim_alignment, select_latest_alignment
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.orchestration.evaluation import evaluate_and_persist

from tests.edge_support import (
    T0,
    VERDICT_TABLES,
    assert_prefix,
    claim,
    count_rows,
    dump_tables,
    make_file_world,
    ms,
    no_leaks,  # noqa: F401  (fixture)
    open_repo,
    run_threads,
)
from tests.trusted_fixtures import trusted_observation

pytestmark = pytest.mark.usefixtures("no_leaks")


def _world(tmp_path):
    """File DB with one success claim and one in-window trusted positive observation."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        repo.insert_claim(claim(w.execution_id, "success"))
        c_claim = repo.committed_seq_cutoff()
        trusted_observation(repo, w.execution_id, w.condition, "positive", T0 + ms(500))
        c_pos = repo.committed_seq_cutoff()
    finally:
        repo.close()
    return w, c_claim, c_pos


def _count_where(path: str, sql: str) -> int:
    conn = sqlite3.connect(path)
    try:
        return int(conn.execute(sql).fetchone()[0])
    finally:
        conn.close()


def _assert_alignment_follows_current_verdict(path: str, xid: str) -> None:
    repo = open_repo(path)
    try:
        current = select_current(VerdictHistoryWriter(repo.connection).history(xid))
        latest = select_latest_alignment(repo.list_alignments(xid))
        assert current is not None and latest is not None
        expected = derive_claim_alignment(current.verdict, repo.list_claims(xid), execution_id=xid)
        assert latest.alignment == expected.alignment
    finally:
        repo.close()


@pytest.mark.parametrize("repeat", range(3))
def test_eight_threads_same_cutoff_yield_one_verdict_one_alignment_one_findings_set(
    tmp_path, repeat
) -> None:
    w, _, c_pos = _world(tmp_path)
    xid = w.execution_id

    def worker(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        try:
            start.wait()
            out = evaluate_and_persist(
                repo,
                ManualClock(start=T0),
                xid,
                evaluation_time=T0 + ms(1000),
                seq_cutoff=c_pos,
            )
            return out.verdict, out.verdict_record.id, out.alignment_record.id
        finally:
            repo.close()

    results, errors = run_threads([worker] * 8)
    assert errors == []
    assert {r[0] for r in results} == {"VERIFIED"}
    assert len({r[1] for r in results}) == 1  # every caller sees the SAME verdict row
    assert len({r[2] for r in results}) == 1  # ... and the SAME alignment row
    assert count_rows(w.path, "outcome_verdict") == 1
    assert count_rows(w.path, "claim_alignment") == 1
    support_sql = "SELECT COUNT(*) FROM verification_finding WHERE kind='support'"
    assert _count_where(w.path, support_sql) == 1
    # No finding exists twice (same natural key).
    assert (
        _count_where(
            w.path,
            "SELECT COUNT(*) FROM (SELECT 1 FROM verification_finding "
            "GROUP BY execution_id, kind, condition_id, note HAVING COUNT(*) > 1)",
        )
        == 0
    )
    _assert_alignment_follows_current_verdict(w.path, xid)


@pytest.mark.parametrize("seed", range(6))
def test_randomized_interleaving_of_older_and_newer_cutoffs_keeps_alignment_consistent(
    tmp_path, seed
) -> None:
    w, c_claim, c_pos = _world(tmp_path)
    xid = w.execution_id
    seed_repo = open_repo(w.path)
    evaluate_and_persist(seed_repo, ManualClock(start=T0), xid, evaluation_time=T0, seq_cutoff=0)
    seed_repo.close()
    before = dump_tables(w.path, VERDICT_TABLES)
    before_verdict_ids = {row[0] for row in before["outcome_verdict"]}

    rng = random.Random(seed)
    pairs = [(t, c) for t in (0, 500, 1000, 2000, 6000) for c in (0, c_claim, c_pos)]
    threads = 6

    def make_worker(index: int):
        plan = [rng.choice(pairs) for _ in range(5)]  # duplicates across threads on purpose
        rng_local = random.Random(seed * 100 + index)
        rng_local.shuffle(plan)

        def worker(_i: int, start: threading.Barrier):
            repo = open_repo(w.path)
            try:
                start.wait()
                for t, c in plan:
                    evaluate_and_persist(
                        repo, ManualClock(start=T0), xid, evaluation_time=T0 + ms(t), seq_cutoff=c
                    )
                return plan
            finally:
                repo.close()

        return worker

    plans, errors = run_threads([make_worker(i) for i in range(threads)])
    assert errors == []
    after = dump_tables(w.path, VERDICT_TABLES)
    for table in VERDICT_TABLES:
        assert_prefix(before[table], after[table])  # history is append-only
    assert before_verdict_ids <= {row[0] for row in after["outcome_verdict"]}
    requested = {(T0 + ms(t), c) for plan in plans for t, c in plan} | {(T0, 0)}
    stored = _count_where(w.path, "SELECT COUNT(*) FROM outcome_verdict")
    # One row per distinct (time, cutoff) whose outcome is deterministic: never more.
    assert stored <= len(requested)
    assert (
        _count_where(
            w.path,
            "SELECT COUNT(*) FROM (SELECT 1 FROM outcome_verdict "
            "GROUP BY execution_id, evaluation_time, seq_cutoff HAVING COUNT(*) > 1)",
        )
        == 0
    )
    _assert_alignment_follows_current_verdict(w.path, xid)
