"""Preflight Correction #1 — atomic evidence ingestion regression tests.

These assert the fix where a record's ``ingestion_seq`` is allocated AND the
row inserted inside ONE ``BEGIN IMMEDIATE`` transaction committing atomically,
so a committed seq is NEVER published before its backing row is committed.

Covered:

* Unique, strictly-increasing COMMITTED seq across two separate connections to
  the same file DB (the existing concurrency test stays green too).
* A failed insertion (patched failure AFTER the counter UPDATE) publishes
  NEITHER a counter advance NOR a partial row.
* No committed "hole": at any committed cutoff, every seq <= cutoff has a
  committed row (a later committed observation cannot overtake an earlier
  reserved-but-uncommitted one).
* Repeating an as-of query (by seq cutoff) returns the SAME set — rows not
  committed at that cutoff never appear.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_condition_id, new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

CAP = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EXECUTION_ID_PREFIX = "exc_"


def _seed_parents(conn: sqlite3.Connection) -> dict[str, str]:
    contract_id = new_contract_id()
    condition_id = new_condition_id()
    execution_id = new_id(EXECUTION_ID_PREFIX)
    ts = CAP.isoformat()
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", ts),
    )
    conn.execute(
        "INSERT INTO contract_condition "
        "(id, contract_id, observable_source, predicate_json, "
        " observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (condition_id, contract_id, "report_db.rows", '{"operator": "exists"}', 5000, 1),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return {"contract_id": contract_id, "condition_id": condition_id, "execution_id": execution_id}


def _observation(execution_id: str, condition_id: str | None) -> Observation:
    return Observation(
        execution_id=execution_id,
        condition_id=condition_id,
        source="independent",
        observation_type="positive",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
        classification="Recorded_Fact",
    )


def _committed_seqs(path: str) -> list[int]:
    """Read committed ingestion_seq values on a fresh independent connection."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT ingestion_seq FROM observation ORDER BY ingestion_seq"
        ).fetchall()
        return [r["ingestion_seq"] for r in rows]
    finally:
        conn.close()


def _committed_counter(path: str) -> int:
    conn = sqlite3.connect(path)
    try:
        (seq,) = conn.execute("SELECT seq FROM ingestion_counter WHERE id = 1").fetchone()
        return int(seq)
    finally:
        conn.close()


def test_failed_insert_publishes_neither_counter_nor_row(tmp_path) -> None:
    """A failure AFTER the counter UPDATE rolls BOTH the seq and the row back."""
    db_path = str(tmp_path / "evidence.sqlite3")
    repo = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    # One good insert to establish a committed baseline.
    repo.insert_observation(_observation(exec_id, cond_id))
    counter_before = _committed_counter(db_path)
    rows_before = _committed_seqs(db_path)
    assert counter_before == 1
    assert rows_before == [1]

    # Force the INSERT to fail AFTER the counter UPDATE using a real FK
    # violation: an Observation referencing a non-existent condition_id. The
    # BEGIN IMMEDIATE + counter UPDATE have already executed inside the same
    # transaction, so this proves the whole unit rolls back together (the
    # counter increment must NOT survive the failed row insert).
    bad = _observation(exec_id, condition_id=new_condition_id())  # no such condition
    with pytest.raises(sqlite3.IntegrityError):
        repo.insert_observation(bad)
    repo.close()

    # Neither the committed counter nor the committed rows advanced.
    assert _committed_counter(db_path) == counter_before == 1
    assert _committed_seqs(db_path) == rows_before == [1]

    # The next good insert resumes from the unchanged committed counter.
    repo2 = EvidenceRepository.open(db_path, clock=ManualClock())
    nxt = repo2.insert_observation(_observation(exec_id, cond_id)).ingestion_seq
    repo2.close()
    assert nxt == 2  # no gap burned by the failed attempt


def test_no_committed_hole_every_seq_has_a_row(tmp_path) -> None:
    """At any committed cutoff, every seq <= cutoff is backed by a committed row."""
    db_path = str(tmp_path / "evidence.sqlite3")
    repo = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]
    for _ in range(10):
        repo.insert_observation(_observation(exec_id, cond_id))
    cutoff = repo.committed_seq_cutoff()
    repo.close()

    committed = set(_committed_seqs(db_path))
    # Gapless 1..cutoff: every seq at or below the committed boundary exists.
    assert committed == set(range(1, cutoff + 1))


def test_asof_query_by_seq_cutoff_is_stable(tmp_path) -> None:
    """Repeating an as-of query by seq cutoff returns the SAME committed set."""
    db_path = str(tmp_path / "evidence.sqlite3")
    repo = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    first_three = [repo.insert_observation(_observation(exec_id, cond_id)).id for _ in range(3)]
    cutoff = repo.committed_seq_cutoff()

    def asof(c: int) -> set[str]:
        rows = repo.connection.execute(
            "SELECT id FROM observation WHERE ingestion_seq <= ? ORDER BY ingestion_seq",
            (c,),
        ).fetchall()
        return {r["id"] for r in rows}

    snapshot = asof(cutoff)
    assert snapshot == set(first_three)

    # Ingest more AFTER taking the cutoff; the as-of query at the OLD cutoff is
    # unchanged — later-committed rows never appear in an earlier as-of set.
    for _ in range(4):
        repo.insert_observation(_observation(exec_id, cond_id))
    assert asof(cutoff) == snapshot
    repo.close()


def test_concurrent_cross_connection_committed_seq_unique_increasing(tmp_path) -> None:
    """Two connections hand out globally unique, gapless COMMITTED seqs.

    Mirrors the repository concurrency test but asserts on the COMMITTED state
    read from a third independent connection, proving no committed seq is
    visible without its row.
    """
    db_path = str(tmp_path / "evidence.sqlite3")
    setup = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(setup.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]
    setup.close()

    per_worker = 20
    results: dict[int, list[int]] = {0: [], 1: []}
    errors: list[Exception] = []
    start = threading.Barrier(2)

    def worker(worker_id: int) -> None:
        repo = EvidenceRepository.open(db_path, clock=ManualClock())
        try:
            start.wait()
            for _ in range(per_worker):
                results[worker_id].append(
                    repo.insert_observation(_observation(exec_id, cond_id)).ingestion_seq
                )
        except Exception as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            repo.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in (0, 1)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"worker errors: {errors}"
    total = per_worker * 2
    committed = _committed_seqs(db_path)
    assert committed == list(range(1, total + 1))  # gapless, unique, increasing
    returned = sorted(results[0] + results[1])
    assert returned == committed  # every returned seq is a committed seq
