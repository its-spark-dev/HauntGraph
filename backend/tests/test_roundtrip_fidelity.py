"""Preflight Correction #2 — schema/model round-trip fidelity.

* ExecutionClaim.ingestion_seq survives unchanged (non-zero, equal to the
  stamped value) — the claim row persists its real stamped seq, not 0.
* RunManifest stable identity (mft_ id) + provenance fields survive persistence
  unchanged — the minted id is persisted and read back, not silently dropped.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.evidence import ExecutionClaim, RunManifest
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


def test_claim_ingestion_seq_survives_nonzero_and_equal() -> None:
    """A reloaded ExecutionClaim reports its ACTUAL stamped ingestion_seq."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id = ids["execution_id"]

    claim = ExecutionClaim(
        execution_id=exec_id,
        reported_status="success",
        detail={"note": "ok"},
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
    )
    stored = repo.insert_claim(claim)
    assert stored.ingestion_seq > 0  # a real stamped value, never a synthetic 0

    loaded = repo.get_claim(stored.id)
    assert loaded is not None
    assert loaded.ingestion_seq == stored.ingestion_seq  # survives unchanged
    assert loaded.capture_ts == stored.capture_ts
    assert loaded.ingestion_ts == stored.ingestion_ts
    repo.close()


def test_claim_seq_interleaves_with_other_evidence() -> None:
    """A claim's persisted seq reflects its real position in the global order."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    from hauntgraph.models.evidence import Observation

    def _obs() -> Observation:
        return Observation(
            execution_id=exec_id,
            condition_id=cond_id,
            source="independent",
            observation_type="positive",
            capture_ts=CAP,
            ingestion_seq=0,
            ingestion_ts=CAP,
            classification="Recorded_Fact",
        )

    s1 = repo.insert_observation(_obs()).ingestion_seq
    claim = repo.insert_claim(
        ExecutionClaim(
            execution_id=exec_id,
            reported_status="success",
            detail={},
            capture_ts=CAP,
            ingestion_seq=0,
            ingestion_ts=CAP,
        )
    )
    s3 = repo.insert_observation(_obs()).ingestion_seq

    # The claim sits strictly between the two observations in the global order,
    # and that real seq is persisted (reloaded value equals the stamped one).
    assert s1 < claim.ingestion_seq < s3
    assert repo.get_claim(claim.id).ingestion_seq == claim.ingestion_seq
    repo.close()


def test_manifest_stable_id_and_provenance_survive() -> None:
    """RunManifest mft_ id + provenance fields survive persistence unchanged."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, contract_id = ids["execution_id"], ids["contract_id"]

    manifest = RunManifest(
        execution_id=exec_id,
        task_identity="task-1",
        contract_id=contract_id,
        contract_version="1",
        logical_input_digest="digest-in",
        fault_config_digest="digest-fault",
        fault_seed=42,
        implementation_version_label="buggy",
        source_digest="src-digest",
        change_reference=None,
        report_db_identity="run-uuid-xyz",
        created_at=CAP,
    )
    minted_id = manifest.id
    assert minted_id.startswith("mft_")

    repo.insert_manifest(manifest)
    loaded = repo.get_manifest(exec_id)
    assert loaded is not None
    # The stable mft_ id is preserved exactly, not regenerated or dropped.
    assert loaded.id == minted_id
    # Provenance fields survive unchanged.
    assert loaded.task_identity == "task-1"
    assert loaded.logical_input_digest == "digest-in"
    assert loaded.fault_config_digest == "digest-fault"
    assert loaded.fault_seed == 42
    assert loaded.source_digest == "src-digest"
    assert loaded.report_db_identity == "run-uuid-xyz"
    assert loaded.created_at == CAP
    repo.close()
