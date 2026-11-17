"""Task 3.3 — superseded/absent retention with historical as-of integrity.

* Superseding an Observation retains the ORIGINAL row + original ingestion_seq.
* An as-of query at a cutoff BEFORE the supersession sees it active; at/after
  the supersession sees it superseded/absent (historical as-of integrity).
* An evidence-gap Finding references ZERO observations + the unmet condition.
* A timestamp-less import is rejected with a recorded Finding.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_condition_id, new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository, TimestamplessImportError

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


def _observation(
    execution_id: str, condition_id: str | None, payload: dict | None = None
) -> Observation:
    return Observation(
        execution_id=execution_id,
        condition_id=condition_id,
        source="independent",
        observation_type="positive",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
        classification="Recorded_Fact",
        payload=payload or {},
    )


def test_supersede_retains_row_and_original_seq() -> None:
    """Superseding retains the original row and its original ingestion_seq."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    stored = repo.insert_observation(_observation(exec_id, cond_id))
    original_seq = stored.ingestion_seq

    boundary = repo.supersede_observation(stored.id, new_status="superseded")
    assert boundary > original_seq  # the transition got its own later boundary

    # The original row is still present, with its ORIGINAL ingestion_seq intact.
    reloaded = repo.get_observation(stored.id)
    assert reloaded is not None
    assert reloaded.ingestion_seq == original_seq
    assert reloaded.status == "superseded"  # plain read reflects current state
    repo.close()


def test_asof_status_respects_supersession_boundary() -> None:
    """As-of status: active before the boundary, superseded at/after it."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    stored = repo.insert_observation(_observation(exec_id, cond_id))
    original_seq = stored.ingestion_seq
    boundary = repo.supersede_observation(stored.id, new_status="absent")

    # Cutoff strictly BEFORE the transition boundary → still active.
    assert repo.observation_status_as_of(stored.id, boundary - 1) == "active"
    assert repo.observation_status_as_of(stored.id, original_seq) == "active"
    # Cutoff AT or AFTER the transition boundary → the recorded terminal status.
    assert repo.observation_status_as_of(stored.id, boundary) == "absent"
    assert repo.observation_status_as_of(stored.id, boundary + 5) == "absent"
    repo.close()


def test_evidence_gap_finding_references_zero_observations() -> None:
    """An evidence-gap Finding references zero obs + the unmet condition id."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    finding = repo.record_evidence_gap_finding(exec_id, cond_id)
    assert finding.kind == "evidence_gap"
    assert finding.condition_id == cond_id
    assert finding.observation_ids == []

    (join_count,) = repo.connection.execute(
        "SELECT COUNT(*) FROM finding_observation WHERE finding_id = ?",
        (finding.id,),
    ).fetchone()
    assert join_count == 0
    row = repo.connection.execute(
        "SELECT condition_id, kind FROM verification_finding WHERE id = ?",
        (finding.id,),
    ).fetchone()
    assert row["condition_id"] == cond_id
    assert row["kind"] == "evidence_gap"
    repo.close()


def test_timestampless_import_rejected_with_finding() -> None:
    """A timestamp-less imported Observation is rejected with a Finding."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    exec_id, cond_id = ids["execution_id"], ids["condition_id"]

    obs = _observation(exec_id, cond_id, payload={"imported_without_timestamp": True})
    before = repo.connection.execute("SELECT COUNT(*) FROM observation").fetchone()[0]

    with pytest.raises(TimestamplessImportError) as exc:
        repo.ingest_imported_observation(obs)

    # It was NOT stored as a Recorded_Fact: observation count unchanged.
    after = repo.connection.execute("SELECT COUNT(*) FROM observation").fetchone()[0]
    assert after == before

    # A Finding recording the missing timestamp exists and is returned.
    finding = exc.value.finding
    assert finding.kind == "untrusted_timestamp"
    assert finding.condition_id == cond_id
    row = repo.connection.execute(
        "SELECT kind FROM verification_finding WHERE id = ?", (finding.id,)
    ).fetchone()
    assert row["kind"] == "untrusted_timestamp"
    repo.close()
