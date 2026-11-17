"""Task 15.1 — allowlist-first persistence + redaction BEFORE storage.

* A non-allowlisted field is absent from the stored payload (dropped).
* A sensitive value on an allowlisted field is replaced with the placeholder,
  and the original is absent from storage.
* Redaction happens BEFORE write — the raw DB cell never contained the secret.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_condition_id, new_contract_id, new_id
from hauntgraph.store.redaction import (
    ALLOWLIST,
    REDACTION_PLACEHOLDER,
    allowlist_for,
    redact_payload,
)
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


def _obs(execution_id: str, condition_id: str, payload: dict) -> Observation:
    return Observation(
        execution_id=execution_id,
        condition_id=condition_id,
        source="independent",
        observation_type="positive",
        capture_ts=CAP,
        ingestion_seq=0,
        ingestion_ts=CAP,
        classification="Recorded_Fact",
        payload=payload,
    )


# --- pure function behaviour -------------------------------------------------


def test_allowlist_enumerated_per_type() -> None:
    """The allowlist is enumerated per payload kind in the module."""
    assert "positive" in ALLOWLIST
    assert "claim" in ALLOWLIST
    assert "default" in ALLOWLIST
    assert allowlist_for("unknown_kind") == ALLOWLIST["default"]


def test_non_allowlisted_field_dropped() -> None:
    out = redact_payload({"present": True, "internal_pointer": "0xDEAD"}, "positive")
    assert out == {"present": True}
    assert "internal_pointer" not in out


def test_sensitive_value_redacted_on_allowlisted_field() -> None:
    out = redact_payload({"note": "Bearer abc123TOKENvalue456"}, "positive")
    assert out["note"] == REDACTION_PLACEHOLDER


def test_sensitive_key_name_redacted() -> None:
    out = redact_payload({"token": "anything", "note": "ok"}, "claim")
    # "token" is not allowlisted for claim → dropped entirely.
    assert "token" not in out
    assert out["note"] == "ok"


# --- integration via the repository insert path (pre-persistence) ------------


def test_non_allowlisted_field_absent_from_stored_payload() -> None:
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    stored = repo.insert_observation(
        _obs(ids["execution_id"], ids["condition_id"], {"present": True, "secret_path": "/etc/x"})
    )
    loaded = repo.get_observation(stored.id)
    assert loaded is not None
    assert "secret_path" not in loaded.payload
    assert loaded.payload == {"present": True}
    repo.close()


def test_sensitive_value_replaced_and_original_absent_from_storage() -> None:
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    secret = "sk-ABCDEF0123456789abcdef"
    stored = repo.insert_observation(
        _obs(ids["execution_id"], ids["condition_id"], {"present": True, "value": secret})
    )
    loaded = repo.get_observation(stored.id)
    assert loaded is not None
    assert loaded.payload["value"] == REDACTION_PLACEHOLDER
    assert secret not in json.dumps(loaded.payload)
    repo.close()


def test_redaction_happens_before_write_raw_cell_has_no_secret(tmp_path) -> None:
    """Read the raw DB cell directly: the secret was never written to storage."""
    db_path = str(tmp_path / "evidence.sqlite3")
    repo = EvidenceRepository.open(db_path, clock=ManualClock())
    ids = _seed_parents(repo.connection)
    secret = "AKIAIOSFODNN7EXAMPLE"
    stored = repo.insert_observation(
        _obs(ids["execution_id"], ids["condition_id"], {"value": secret, "drop_me": "zzz"})
    )
    repo.close()

    # Independent raw read of the stored cell — no repository/model in the path.
    raw = sqlite3.connect(db_path)
    try:
        (payload_json,) = raw.execute(
            "SELECT payload_json FROM observation WHERE id = ?", (stored.id,)
        ).fetchone()
    finally:
        raw.close()

    assert secret not in payload_json  # the secret never reached the DB cell
    assert "drop_me" not in payload_json  # non-allowlisted field never written
    assert REDACTION_PLACEHOLDER in payload_json


def test_claim_detail_redacted_pre_persistence() -> None:
    """ExecutionClaim detail is allowlisted + redacted before write too."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    from hauntgraph.models.evidence import ExecutionClaim

    claim = repo.insert_claim(
        ExecutionClaim(
            execution_id=ids["execution_id"],
            reported_status="success",
            detail={"note": "ok", "password": "hunter2", "extra_junk": 1},
            capture_ts=CAP,
            ingestion_seq=0,
            ingestion_ts=CAP,
        )
    )
    loaded = repo.get_claim(claim.id)
    assert loaded is not None
    assert "extra_junk" not in loaded.detail  # non-allowlisted dropped
    assert "password" not in loaded.detail  # not allowlisted for claim → dropped
    assert loaded.detail["note"] == "ok"
    repo.close()
