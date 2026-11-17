"""committed_seq_cutoff() must cover supersession boundaries.

Supersession allocates ``superseded_at_seq`` from the same counter as evidence
rows, so the committed cutoff is the COMMITTED counter value, not max(row seq).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hauntgraph.engine.admissibility import committed_seq_cutoff, repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    condition_binding_digest,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

CAP = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
COND_ID = "cnd_target"
WINDOW_MS = 5000


def _seed(conn: sqlite3.Connection, cond_id: str = COND_ID) -> str:
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", CAP.isoformat()),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (cond_id, contract_id, "report_db.rows", '{"operator": "exists"}', WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


def _obs(execution_id: str, condition_id: str = COND_ID, source: str = "client") -> Observation:
    return Observation(
        execution_id=execution_id,
        condition_id=condition_id,
        source=source,
        observation_type="positive",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
        classification="Recorded_Fact",
    )


def _counter(path: str) -> int:
    conn = sqlite3.connect(path)
    try:
        (seq,) = conn.execute("SELECT seq FROM ingestion_counter WHERE id = 1").fetchone()
        return int(seq)
    finally:
        conn.close()


def test_cutoff_covers_supersession_boundary() -> None:
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    exe = _seed(repo.connection)
    stored = repo.insert_observation(_obs(exe))
    before = repo.committed_seq_cutoff()
    assert before == stored.ingestion_seq

    boundary = repo.supersede_observation(stored.id, new_status="superseded")  # no later insert
    after = repo.committed_seq_cutoff()
    assert after >= boundary > before
    assert committed_seq_cutoff(repo) == after
    assert repo.observation_status_as_of(stored.id, after) == "superseded"
    assert repo.observation_status_as_of(stored.id, before) == "active"
    repo.close()


def test_failed_supersession_does_not_advance_cutoff() -> None:
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    exe = _seed(repo.connection)
    stored = repo.insert_observation(_obs(exe))
    before = repo.committed_seq_cutoff()

    with pytest.raises(KeyError):
        repo.supersede_observation("obs_missing")
    assert repo.committed_seq_cutoff() == before

    # Failure AFTER the counter UPDATE: make the status UPDATE fail via a trigger.
    repo.connection.execute(
        "CREATE TEMP TRIGGER boom BEFORE UPDATE ON observation "
        "BEGIN SELECT RAISE(ABORT, 'injected'); END"
    )
    with pytest.raises(sqlite3.DatabaseError):
        repo.supersede_observation(stored.id)
    repo.connection.execute("DROP TRIGGER boom")

    assert repo.committed_seq_cutoff() == before
    assert repo.observation_status_as_of(stored.id, before + 10) == "active"
    # No burned seq: the next allocation follows the unchanged counter.
    assert repo.supersede_observation(stored.id) == before + 1
    repo.close()


def test_cutoff_across_connections_reflects_only_committed(tmp_path: Path) -> None:
    db_path = str(tmp_path / "evidence.sqlite3")
    writer = EvidenceRepository.open(db_path, clock=ManualClock())
    exe = _seed(writer.connection)
    reader = EvidenceRepository.open(db_path, clock=ManualClock())

    stored = writer.insert_observation(_obs(exe))
    assert reader.committed_seq_cutoff() == stored.ingestion_seq

    boundary = writer.supersede_observation(stored.id)
    assert reader.committed_seq_cutoff() == boundary
    assert reader.observation_status_as_of(stored.id, reader.committed_seq_cutoff()) == "superseded"

    # An open, uncommitted allocation on the writer is invisible to the reader.
    writer.connection.execute("BEGIN IMMEDIATE")
    writer._allocate_seq_in_tx()
    assert _counter(db_path) == boundary
    writer.connection.rollback()
    assert reader.committed_seq_cutoff() == boundary
    assert writer.committed_seq_cutoff() == boundary

    writer.close()
    reader.close()


def test_end_to_end_evaluation_before_and_after_supersession() -> None:
    clock = ManualClock()
    repo = EvidenceRepository.open_memory(clock=clock)
    exe = _seed(repo.connection)
    cond = ContractCondition(
        id=COND_ID, observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )
    now = clock.now()
    expiry = now + timedelta(milliseconds=WINDOW_MS)
    identity = TrustedProvenanceIdentity(repo.provenance_verifier())
    resolver = repository_status_as_of(repo)

    stored = repo.trusted_observation_writer().insert_checker_observation(
        _obs(exe, source=INDEPENDENT_CHECKER_SOURCE).model_copy(update={"capture_ts": now}),
        source_of_truth_id="db_1",
        snapshot_id="snap_1",
        condition_binding=condition_binding_digest(cond, "1"),
    )

    def evaluate(cutoff: int):
        return evaluate_condition(
            cond,
            [stored],
            now,
            cutoff,
            expiry,
            identity=identity,
            status_as_of=resolver,
            verifier=repo.provenance_verifier(),
            contract_version="1",
        )

    old_cutoff = repo.committed_seq_cutoff()
    assert evaluate(old_cutoff).result == "SATISFIED"

    repo.supersede_observation(stored.id, new_status="superseded")
    new_cutoff = repo.committed_seq_cutoff()
    assert new_cutoff > old_cutoff
    assert evaluate(new_cutoff).result != "SATISFIED"
    assert evaluate(old_cutoff).result == "SATISFIED"  # historical as-of preserved
    repo.close()
