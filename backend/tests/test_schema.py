"""Tests for the Task 3.1 Evidence_Store SQLite schema.

These exercise the schema DDL only (no repository layer): that every distinct
record type creates and round-trips in its own table with stable typed-ULID
ids, that foreign-key enforcement is actually ON, that FK and enum CHECK
violations are rejected, that the append-only verdict table accepts a history
of multiple rows per execution, and that a nullable ``condition_id`` plus an
evidence-gap finding with zero join rows are allowed.
"""

from __future__ import annotations

import json
import sqlite3

import pytest
from hauntgraph.models.ids import (
    CLAIM_ALIGNMENT_ID_PREFIX,
    CONDITION_ID_PREFIX,
    CONTRACT_ID_PREFIX,
    EXECUTION_CLAIM_ID_PREFIX,
    FIX_ID_PREFIX,
    OBSERVATION_ID_PREFIX,
    OUTCOME_VERDICT_ID_PREFIX,
    RETEST_ID_PREFIX,
    RUN_MANIFEST_ID_PREFIX,
    TOOL_INVOCATION_ID_PREFIX,
    VERIFICATION_FINDING_ID_PREFIX,
    new_claim_alignment_id,
    new_condition_id,
    new_contract_id,
    new_execution_claim_id,
    new_fix_id,
    new_id,
    new_observation_id,
    new_outcome_verdict_id,
    new_retest_id,
    new_run_manifest_id,
    new_tool_invocation_id,
    new_verification_finding_id,
)
from hauntgraph.store.schema import connect, connect_memory, create_schema

TS = "2025-01-01T12:00:00+00:00"
EXECUTION_ID_PREFIX = "exc_"


def _seed_contract_and_execution(conn: sqlite3.Connection) -> dict[str, str]:
    """Insert a contract, condition, and execution; return their ids."""
    contract_id = new_contract_id()
    condition_id = new_condition_id()
    execution_id = new_id(EXECUTION_ID_PREFIX)

    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) " "VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", TS),
    )
    conn.execute(
        "INSERT INTO contract_condition "
        "(id, contract_id, observable_source, predicate_json, "
        " observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (
            condition_id,
            contract_id,
            "report_db.rows",
            json.dumps({"operator": "exists"}),
            5000,
            1,
        ),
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


def test_schema_creates_and_round_trips() -> None:
    """Store then read back at least one row of EACH record type.

    Every record lives in its own distinct table and keeps its stable
    typed-ULID id unchanged through the round trip.
    """
    conn = connect_memory()
    create_schema(conn)
    ids = _seed_contract_and_execution(conn)
    execution_id = ids["execution_id"]
    condition_id = ids["condition_id"]
    contract_id = ids["contract_id"]

    claim_id = new_execution_claim_id()
    obs_id = new_observation_id()
    tli_id = new_tool_invocation_id()
    finding_id = new_verification_finding_id()
    verdict_id = new_outcome_verdict_id()
    alignment_id = new_claim_alignment_id()
    fix_id = new_fix_id()
    retest_id = new_retest_id()
    manifest_id = new_run_manifest_id()

    conn.execute(
        "INSERT INTO execution_claim "
        "(id, execution_id, reported_status, detail_json, "
        " capture_ts, ingestion_seq, ingestion_ts, audit_ts, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (claim_id, execution_id, "success", json.dumps({}), TS, 3, TS, TS, TS),
    )
    conn.execute(
        "INSERT INTO observation "
        "(id, execution_id, condition_id, source, observation_type, "
        " capture_ts, ingestion_seq, ingestion_ts, audit_ts, is_fixture, "
        " timestamp_trusted, classification, status, payload_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            obs_id,
            execution_id,
            condition_id,
            "independent",
            "authoritative_negative",
            TS,
            1,
            TS,
            TS,
            1,
            1,
            "Recorded_Fact",
            "active",
            json.dumps({}),
        ),
    )
    conn.execute(
        "INSERT INTO tool_invocation "
        "(id, execution_id, tool_name, attempt_number, outcome, "
        " capture_ts, ingestion_seq, ingestion_ts, audit_ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (tli_id, execution_id, "persist", 1, "rolled_back", TS, 2, TS, TS),
    )
    conn.execute(
        "INSERT INTO verification_finding "
        "(id, execution_id, condition_id, kind, classification, note, "
        " recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            finding_id,
            execution_id,
            condition_id,
            "support",
            "Deterministic_Finding",
            "backs the verdict",
            TS,
        ),
    )
    conn.execute(
        "INSERT INTO finding_observation (finding_id, observation_id) " "VALUES (?, ?)",
        (finding_id, obs_id),
    )
    conn.execute(
        "INSERT INTO outcome_verdict "
        "(id, execution_id, verdict, per_condition_json, "
        " evaluation_time, seq_cutoff, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            verdict_id,
            execution_id,
            "VIOLATION",
            json.dumps({condition_id: "VIOLATION"}),
            TS,
            1,
            TS,
        ),
    )
    conn.execute(
        "INSERT INTO claim_alignment "
        "(id, execution_id, alignment, recorded_at) VALUES (?, ?, ?, ?)",
        (alignment_id, execution_id, "OVERCLAIM", TS),
    )
    conn.execute(
        "INSERT INTO fix "
        "(id, execution_before_id, change_reference, change_reference_kind, "
        " fix_evidence_status) VALUES (?, ?, ?, ?, ?)",
        (fix_id, execution_id, "deadbeef", "git_sha", "unverified"),
    )
    conn.execute(
        "INSERT INTO retest "
        "(id, fix_id, execution_after_id, equivalence_ok) "
        "VALUES (?, ?, ?, ?)",
        (retest_id, fix_id, execution_id, 1),
    )
    conn.execute(
        "INSERT INTO run_manifest "
        "(execution_id, id, task_identity, contract_id, contract_version, "
        " logical_input_digest, fault_config_digest, fault_seed, "
        " implementation_version_label, report_db_identity, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            execution_id,
            manifest_id,
            "task-1",
            contract_id,
            "1",
            "digest-in",
            "digest-fault",
            42,
            "buggy",
            "run-uuid-xyz",
            TS,
        ),
    )
    conn.commit()

    # Each record type reads back from its own distinct table with its id.
    def _one(sql: str, *params: object) -> sqlite3.Row:
        return conn.execute(sql, params).fetchone()

    assert _one("SELECT id FROM outcome_contract WHERE id = ?", contract_id)[0] == (contract_id)
    assert _one("SELECT id FROM contract_condition WHERE id = ?", condition_id)[0] == condition_id
    assert _one("SELECT id FROM execution WHERE id = ?", execution_id)[0] == (execution_id)
    assert _one("SELECT id FROM execution_claim WHERE id = ?", claim_id)[0] == (claim_id)
    obs_row = _one("SELECT * FROM observation WHERE id = ?", obs_id)
    assert obs_row["id"] == obs_id
    assert obs_row["observation_type"] == "authoritative_negative"
    assert obs_row["ingestion_seq"] == 1
    assert _one("SELECT id FROM tool_invocation WHERE id = ?", tli_id)[0] == tli_id
    assert _one("SELECT id FROM verification_finding WHERE id = ?", finding_id)[0] == finding_id
    assert (
        _one(
            "SELECT finding_id FROM finding_observation WHERE finding_id = ?",
            finding_id,
        )[0]
        == finding_id
    )
    assert _one("SELECT id FROM outcome_verdict WHERE id = ?", verdict_id)[0] == (verdict_id)
    assert _one("SELECT id FROM claim_alignment WHERE id = ?", alignment_id)[0] == alignment_id
    assert _one("SELECT id FROM fix WHERE id = ?", fix_id)[0] == fix_id
    assert _one("SELECT id FROM retest WHERE id = ?", retest_id)[0] == retest_id
    assert (
        _one(
            "SELECT execution_id FROM run_manifest WHERE execution_id = ?",
            execution_id,
        )[0]
        == execution_id
    )

    # ids are typed-ULIDs with the expected prefixes (stable, distinct tables).
    assert contract_id.startswith(CONTRACT_ID_PREFIX)
    assert condition_id.startswith(CONDITION_ID_PREFIX)
    assert claim_id.startswith(EXECUTION_CLAIM_ID_PREFIX)
    assert obs_id.startswith(OBSERVATION_ID_PREFIX)
    assert tli_id.startswith(TOOL_INVOCATION_ID_PREFIX)
    assert finding_id.startswith(VERIFICATION_FINDING_ID_PREFIX)
    assert verdict_id.startswith(OUTCOME_VERDICT_ID_PREFIX)
    assert alignment_id.startswith(CLAIM_ALIGNMENT_ID_PREFIX)
    assert fix_id.startswith(FIX_ID_PREFIX)
    assert retest_id.startswith(RETEST_ID_PREFIX)
    assert manifest_id.startswith(RUN_MANIFEST_ID_PREFIX)

    conn.close()


def test_foreign_keys_pragma_is_on() -> None:
    """The helper connection reports foreign-key enforcement ON."""
    conn = connect_memory()
    (enabled,) = conn.execute("PRAGMA foreign_keys").fetchone()
    assert enabled == 1
    conn.close()


def test_foreign_keys_on_for_file_connection(tmp_path) -> None:
    """A file-backed helper connection also has foreign keys ON."""
    db_path = str(tmp_path / "evidence.sqlite3")
    conn = connect(db_path)
    (enabled,) = conn.execute("PRAGMA foreign_keys").fetchone()
    assert enabled == 1
    conn.close()


def test_fk_violation_is_rejected() -> None:
    """Inserting a child row with a non-existent parent id is rejected."""
    conn = connect_memory()
    create_schema(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO execution_claim "
            "(id, execution_id, reported_status, detail_json, recorded_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                new_execution_claim_id(),
                new_id(EXECUTION_ID_PREFIX),  # no such execution
                "success",
                json.dumps({}),
                TS,
            ),
        )
    conn.close()


def test_enum_check_violation_is_rejected() -> None:
    """A bogus observation_type violates the CHECK constraint."""
    conn = connect_memory()
    create_schema(conn)
    ids = _seed_contract_and_execution(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO observation "
            "(id, execution_id, condition_id, source, observation_type, "
            " capture_ts, ingestion_seq, ingestion_ts, classification, "
            " payload_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                new_observation_id(),
                ids["execution_id"],
                ids["condition_id"],
                "independent",
                "bogus",  # not in the closed enum
                TS,
                1,
                TS,
                "Recorded_Fact",
                json.dumps({}),
            ),
        )
    conn.close()


def test_verdict_history_accepts_multiple_rows_per_execution() -> None:
    """The append-only verdict table holds a history for one execution."""
    conn = connect_memory()
    create_schema(conn)
    ids = _seed_contract_and_execution(conn)
    execution_id = ids["execution_id"]

    first_id = new_outcome_verdict_id()
    second_id = new_outcome_verdict_id()
    conn.execute(
        "INSERT INTO outcome_verdict "
        "(id, execution_id, verdict, per_condition_json, "
        " evaluation_time, seq_cutoff, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (first_id, execution_id, "INCONCLUSIVE", json.dumps({}), TS, 1, TS),
    )
    conn.execute(
        "INSERT INTO outcome_verdict "
        "(id, execution_id, verdict, per_condition_json, "
        " evaluation_time, seq_cutoff, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            second_id,
            execution_id,
            "VERIFIED",
            json.dumps({}),
            "2025-01-01T12:00:05+00:00",
            5,
            "2025-01-01T12:00:05+00:00",
        ),
    )
    conn.commit()

    rows = conn.execute(
        "SELECT id, verdict FROM outcome_verdict WHERE execution_id = ? "
        "ORDER BY recorded_at ASC",
        (execution_id,),
    ).fetchall()
    assert [r["verdict"] for r in rows] == ["INCONCLUSIVE", "VERIFIED"]
    assert {r["id"] for r in rows} == {first_id, second_id}
    conn.close()


def test_evidence_gap_finding_nullable_condition_and_zero_join_rows() -> None:
    """A finding allows NULL condition_id and an evidence-gap has zero obs.

    ``verification_finding.condition_id`` is nullable (execution-scoped
    findings), and an evidence-gap finding references zero rows in the
    ``finding_observation`` join table.
    """
    conn = connect_memory()
    create_schema(conn)
    ids = _seed_contract_and_execution(conn)
    execution_id = ids["execution_id"]

    # Execution-scoped finding: NULL condition_id is allowed.
    exec_scoped_id = new_verification_finding_id()
    conn.execute(
        "INSERT INTO verification_finding "
        "(id, execution_id, condition_id, kind, classification, note, "
        " recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            exec_scoped_id,
            execution_id,
            None,  # nullable
            "conflicting_claims",
            "Deterministic_Finding",
            "",
            TS,
        ),
    )

    # Evidence-gap finding tied to the unmet condition, referencing zero obs.
    gap_id = new_verification_finding_id()
    conn.execute(
        "INSERT INTO verification_finding "
        "(id, execution_id, condition_id, kind, classification, note, "
        " recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            gap_id,
            execution_id,
            ids["condition_id"],
            "evidence_gap",
            "Deterministic_Finding",
            "no admissible observation",
            TS,
        ),
    )
    conn.commit()

    null_cond = conn.execute(
        "SELECT condition_id FROM verification_finding WHERE id = ?",
        (exec_scoped_id,),
    ).fetchone()[0]
    assert null_cond is None

    (join_count,) = conn.execute(
        "SELECT COUNT(*) FROM finding_observation WHERE finding_id = ?",
        (gap_id,),
    ).fetchone()
    assert join_count == 0
    conn.close()
