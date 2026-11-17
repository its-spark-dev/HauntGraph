"""Tests for the Task 3.2 Evidence_Store repository layer.

These exercise the repository on top of the Task 3.1 schema:

* ``test_ingestion_seq_monotonic`` — a sequence of inserts yields strictly
  increasing, unique ``ingestion_seq`` values.
* ``test_manifest_insert_only`` — a manifest inserts once; a second insert for
  the same ``execution_id`` raises and leaves the stored row unchanged; no
  mutating manifest API is exposed.
* round-trip tests for each record type (ids unchanged, correct prefixes,
  fields equal).
* ``test_concurrent_cross_connection_seq_unique_and_monotonic`` — two separate
  connections against the same file DB interleave inserts; combined seq values
  are globally unique and strictly increasing in commit order.
* ``test_ingestion_seq_survives_restart`` — reopening a repository on the same
  file continues the sequence from the persisted max (never resets).
* ``test_ingestion_ts_from_injected_clock`` — logical ``ingestion_ts`` reflects
  the injected ManualClock (advanced between inserts), not wall-clock.
* ``test_repository_connection_has_foreign_keys_on`` — FK enforcement is ON.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.evidence import (
    ExecutionClaim,
    Observation,
    RunManifest,
    ToolInvocation,
)
from hauntgraph.models.ids import (
    EXECUTION_CLAIM_ID_PREFIX,
    OBSERVATION_ID_PREFIX,
    RUN_MANIFEST_ID_PREFIX,
    TOOL_INVOCATION_ID_PREFIX,
    new_condition_id,
    new_contract_id,
    new_id,
)
from hauntgraph.store.repository import EvidenceRepository, ManifestAlreadyExistsError

CAP = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EXECUTION_ID_PREFIX = "exc_"


def _seed_parents(conn: sqlite3.Connection) -> dict[str, str]:
    """Insert a contract, condition and execution (FK parents); return ids."""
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
    return {
        "contract_id": contract_id,
        "condition_id": condition_id,
        "execution_id": execution_id,
    }


def _observation(execution_id: str, condition_id: str) -> Observation:
    """Build an Observation with placeholder seq/ingestion_ts (repo overwrites)."""
    return Observation(
        execution_id=execution_id,
        condition_id=condition_id,
        source="independent",
        observation_type="authoritative_negative",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
        classification="Recorded_Fact",
    )


def _claim(execution_id: str) -> ExecutionClaim:
    return ExecutionClaim(
        execution_id=execution_id,
        reported_status="success",
        detail={"note": "reported ok"},
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
    )


def _tool_invocation(execution_id: str) -> ToolInvocation:
    return ToolInvocation(
        execution_id=execution_id,
        tool_name="persist",
        attempt_number=1,
        outcome="rolled_back",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
    )


def _manifest(execution_id: str, contract_id: str) -> RunManifest:
    return RunManifest(
        execution_id=execution_id,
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


# --------------------------------------------------------------------------
# Monotonic ingestion marker
# --------------------------------------------------------------------------


def test_ingestion_seq_monotonic() -> None:
    """A sequence of inserts yields strictly increasing, unique seq values."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    seqs: list[int] = []
    for _ in range(5):
        seqs.append(repo.insert_observation(_observation(exec_id, cond_id)).ingestion_seq)
        seqs.append(repo.insert_claim(_claim(exec_id)).ingestion_seq)
        seqs.append(repo.insert_tool_invocation(_tool_invocation(exec_id)).ingestion_seq)

    assert seqs == sorted(seqs)  # strictly increasing order of assignment
    assert len(set(seqs)) == len(seqs)  # unique, no duplicates
    # gapless, strictly +1 each step
    assert all(b - a == 1 for a, b in zip(seqs, seqs[1:], strict=False))
    repo.close()


# --------------------------------------------------------------------------
# Insert-only manifest
# --------------------------------------------------------------------------


def test_manifest_insert_only() -> None:
    """First insert succeeds; a second raises and leaves the row unchanged."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, contract_id = ids["execution_id"], ids["contract_id"]

    repo.insert_manifest(_manifest(exec_id, contract_id))
    first = repo.get_manifest(exec_id)
    assert first is not None
    assert first.task_identity == "task-1"
    assert first.execution_id == exec_id

    # A second insert for the SAME execution_id must raise.
    mutated = _manifest(exec_id, contract_id).model_copy(
        update={"task_identity": "task-HIJACKED", "fault_seed": 999}
    )
    with pytest.raises(ManifestAlreadyExistsError):
        repo.insert_manifest(mutated)

    # The stored row is unchanged by the failed second insert.
    after = repo.get_manifest(exec_id)
    assert after is not None
    assert after.task_identity == "task-1"
    assert after.fault_seed == 42
    assert after.execution_id == exec_id

    # No mutating manifest API is exposed on the repository.
    for forbidden in ("update_manifest", "delete_manifest", "upsert_manifest", "set_manifest"):
        assert not hasattr(repo, forbidden)
    repo.close()


# --------------------------------------------------------------------------
# Round-trips
# --------------------------------------------------------------------------


def test_observation_round_trip() -> None:
    """Observation id/prefix/fields survive a store + read-back."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    stored = repo.insert_observation(_observation(ids["execution_id"], ids["condition_id"]))

    loaded = repo.get_observation(stored.id)
    assert loaded is not None
    assert loaded.id == stored.id
    assert loaded.id.startswith(OBSERVATION_ID_PREFIX)
    assert loaded.execution_id == stored.execution_id
    assert loaded.condition_id == stored.condition_id
    assert loaded.source == "independent"
    assert loaded.observation_type == "authoritative_negative"
    assert loaded.capture_ts == CAP
    assert loaded.ingestion_seq == stored.ingestion_seq
    assert loaded.ingestion_ts == stored.ingestion_ts
    assert loaded.classification == "Recorded_Fact"
    assert loaded.status == "active"
    repo.close()


def test_claim_round_trip() -> None:
    """ExecutionClaim id/prefix/fields survive a store + read-back."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    stored = repo.insert_claim(_claim(ids["execution_id"]))

    loaded = repo.get_claim(stored.id)
    assert loaded is not None
    assert loaded.id == stored.id
    assert loaded.id.startswith(EXECUTION_CLAIM_ID_PREFIX)
    assert loaded.execution_id == stored.execution_id
    assert loaded.reported_status == "success"
    assert loaded.detail == {"note": "reported ok"}
    # recorded_at maps to logical ingestion time, from the injected clock.
    assert loaded.ingestion_ts == stored.ingestion_ts
    # Preflight Correction #2a: the claim's REAL stamped ingestion_seq survives
    # (non-zero, equal to the value assigned at write) — never a synthetic 0.
    assert stored.ingestion_seq > 0
    assert loaded.ingestion_seq == stored.ingestion_seq
    assert loaded.capture_ts == stored.capture_ts
    repo.close()


def test_tool_invocation_round_trip() -> None:
    """ToolInvocation id/prefix/fields survive a store + read-back."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    stored = repo.insert_tool_invocation(_tool_invocation(ids["execution_id"]))

    loaded = repo.get_tool_invocation(stored.id)
    assert loaded is not None
    assert loaded.id == stored.id
    assert loaded.id.startswith(TOOL_INVOCATION_ID_PREFIX)
    assert loaded.execution_id == stored.execution_id
    assert loaded.tool_name == "persist"
    assert loaded.attempt_number == 1
    assert loaded.outcome == "rolled_back"
    assert loaded.capture_ts == CAP
    assert loaded.ingestion_seq == stored.ingestion_seq
    assert loaded.ingestion_ts == stored.ingestion_ts
    repo.close()


def test_manifest_round_trip() -> None:
    """RunManifest id/prefix/fields survive a store + read-back."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    stored = repo.insert_manifest(_manifest(ids["execution_id"], ids["contract_id"]))

    loaded = repo.get_manifest(ids["execution_id"])
    assert loaded is not None
    # Preflight Correction #2b: the run_manifest table keeps execution_id as the
    # one-per-execution uniqueness constraint AND persists the stable mft_ id, so
    # the reloaded manifest preserves its mft_ id unchanged (not regenerated).
    assert stored.id.startswith(RUN_MANIFEST_ID_PREFIX)
    assert loaded.id.startswith(RUN_MANIFEST_ID_PREFIX)
    assert loaded.id == stored.id
    assert loaded.execution_id == stored.execution_id
    assert loaded.task_identity == "task-1"
    assert loaded.contract_id == ids["contract_id"]
    assert loaded.contract_version == "1"
    assert loaded.logical_input_digest == "digest-in"
    assert loaded.fault_config_digest == "digest-fault"
    assert loaded.fault_seed == 42
    assert loaded.implementation_version_label == "buggy"
    assert loaded.source_digest == "src-digest"
    assert loaded.change_reference is None
    assert loaded.report_db_identity == "run-uuid-xyz"
    assert loaded.created_at == CAP
    repo.close()


# --------------------------------------------------------------------------
# Concurrent cross-connection ingestion
# --------------------------------------------------------------------------


def test_concurrent_cross_connection_seq_unique_and_monotonic(tmp_path) -> None:
    """Two separate connections to the same file DB hand out unique, ordered seqs.

    A barrier makes both worker threads attempt their inserts at the same time;
    the BEGIN IMMEDIATE write lock serialises them, so the union of assigned
    ``ingestion_seq`` values is globally unique and forms a gapless 1..N range.
    """
    db_path = str(tmp_path / "evidence.sqlite3")
    # Seed parents once on a setup repository (shares the file DB).
    setup = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(setup.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]
    setup.close()

    inserts_per_worker = 25
    results: dict[int, list[int]] = {0: [], 1: []}
    errors: list[Exception] = []
    start = threading.Barrier(2)

    def worker(worker_id: int) -> None:
        repo = EvidenceRepository.open(db_path, clock=ManualClock())
        try:
            start.wait()
            for _ in range(inserts_per_worker):
                seq = repo.insert_observation(_observation(exec_id, cond_id)).ingestion_seq
                results[worker_id].append(seq)
        except Exception as exc:  # pragma: no cover - surfaced via assertion
            errors.append(exc)
        finally:
            repo.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in (0, 1)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"worker errors: {errors}"
    all_seqs = sorted(results[0] + results[1])
    total = inserts_per_worker * 2
    assert len(all_seqs) == total
    assert len(set(all_seqs)) == total  # globally unique, no duplicates
    assert all_seqs == list(range(1, total + 1))  # gapless, strictly increasing

    # Each worker's own observed order is strictly increasing (commit order).
    for seqs in results.values():
        assert seqs == sorted(seqs)
        assert len(set(seqs)) == len(seqs)


# --------------------------------------------------------------------------
# Restart continuation
# --------------------------------------------------------------------------


def test_ingestion_seq_survives_restart(tmp_path) -> None:
    """Reopening a repository on the same file continues from the persisted max."""
    db_path = str(tmp_path / "evidence.sqlite3")

    repo1 = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(repo1.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]
    first = [
        repo1.insert_observation(_observation(exec_id, cond_id)).ingestion_seq for _ in range(3)
    ]
    repo1.close()
    assert first == [1, 2, 3]

    # "Restart": a brand-new repository/connection on the SAME file.
    repo2 = EvidenceRepository.open(db_path, clock=ManualClock())
    resumed = [
        repo2.insert_observation(_observation(exec_id, cond_id)).ingestion_seq for _ in range(2)
    ]
    repo2.close()

    assert resumed == [4, 5]  # continues, never resets to 0/1
    assert min(resumed) > max(first)


# --------------------------------------------------------------------------
# Logical ingestion time from the injected clock + FK enforcement
# --------------------------------------------------------------------------


def test_ingestion_ts_from_injected_clock(tmp_path) -> None:
    """Logical ingestion_ts reflects the injected ManualClock, not wall-clock."""
    clock = ManualClock(start=datetime(2030, 6, 1, tzinfo=UTC))
    repo = EvidenceRepository.open_memory(clock=clock)
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    t0 = clock.now()
    first = repo.insert_observation(_observation(exec_id, cond_id))
    assert first.ingestion_ts == t0

    clock.advance(1000)  # advance logical time by 1s
    second = repo.insert_observation(_observation(exec_id, cond_id))
    assert second.ingestion_ts == t0.replace(second=1)
    assert second.ingestion_ts > first.ingestion_ts

    # The stored logical ingestion_ts is the clock's time, far from wall-clock.
    loaded = repo.get_observation(second.id)
    assert loaded is not None
    assert loaded.ingestion_ts == clock.now()
    assert loaded.ingestion_ts.year == 2030  # injected clock, not real "now"
    repo.close()


def test_repository_connection_has_foreign_keys_on(tmp_path) -> None:
    """Every repository connection enforces foreign keys (memory and file)."""
    mem = EvidenceRepository.open_memory(clock=ManualClock())
    (mem_on,) = mem.connection.execute("PRAGMA foreign_keys").fetchone()
    assert mem_on == 1
    mem.close()

    db_path = str(tmp_path / "evidence.sqlite3")
    filed = EvidenceRepository.open(db_path, clock=ManualClock())
    (file_on,) = filed.connection.execute("PRAGMA foreign_keys").fetchone()
    assert file_on == 1
    filed.close()


def test_observation_insert_rejects_bad_fk() -> None:
    """FK enforcement rejects an Observation referencing a missing execution."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    orphan = _observation(new_id(EXECUTION_ID_PREFIX), new_condition_id())
    with pytest.raises(sqlite3.IntegrityError):
        repo.insert_observation(orphan)
    repo.close()
