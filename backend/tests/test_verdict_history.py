"""Task 5.1 — append-only verdict/alignment history writer + current selection.

* Appending a new evaluation never mutates a prior row (byte-for-byte).
* Current selection: greatest evaluation_time, tie-break by seq_cutoff, then ULID.
* The recorded seq_cutoff on a history row equals the committed boundary passed in.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.models.evidence import OutcomeVerdictRecord
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.schema import connect_memory, create_schema

T0 = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EXECUTION_ID_PREFIX = "exc_"


def _seed_execution(conn: sqlite3.Connection) -> str:
    contract_id = new_contract_id()
    execution_id = new_id(EXECUTION_ID_PREFIX)
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", T0.isoformat()),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


def _raw_rows(conn: sqlite3.Connection, execution_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM outcome_verdict WHERE execution_id = ? ORDER BY recorded_at, id",
        (execution_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def test_append_never_mutates_prior_row() -> None:
    """A later append leaves every earlier row byte-for-byte unchanged."""
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))

    first = writer.append_verdict(
        exec_id, "INCONCLUSIVE", {"cnd_1": "INCONCLUSIVE"}, evaluation_time=T0, seq_cutoff=3
    )
    before = _raw_rows(conn, exec_id)
    assert len(before) == 1

    # Append a reassessment at a later evaluation_time with a higher cutoff.
    writer.append_verdict(
        exec_id,
        "VERIFIED",
        {"cnd_1": "SATISFIED"},
        evaluation_time=T0 + timedelta(seconds=5),
        seq_cutoff=9,
    )
    after = _raw_rows(conn, exec_id)
    assert len(after) == 2

    # The original row is unchanged, field for field.
    original_after = next(r for r in after if r["id"] == first.id)
    assert original_after == before[0]


def test_recorded_seq_cutoff_equals_committed_boundary_passed_in() -> None:
    """The stored seq_cutoff equals the committed boundary given to the writer."""
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))

    committed_boundary = 7
    record = writer.append_verdict(
        exec_id, "PENDING", {}, evaluation_time=T0, seq_cutoff=committed_boundary
    )
    row = conn.execute(
        "SELECT seq_cutoff FROM outcome_verdict WHERE id = ?", (record.id,)
    ).fetchone()
    assert row["seq_cutoff"] == committed_boundary
    # And the reloaded history record reports the same boundary.
    assert writer.history(exec_id)[0].seq_cutoff == committed_boundary


def test_current_selection_greatest_evaluation_time() -> None:
    """Current = greatest evaluation_time."""
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))

    writer.append_verdict(exec_id, "INCONCLUSIVE", {}, evaluation_time=T0, seq_cutoff=1)
    later = writer.append_verdict(
        exec_id, "VERIFIED", {}, evaluation_time=T0 + timedelta(seconds=5), seq_cutoff=2
    )
    result = writer.current(exec_id)
    assert result.current is not None
    assert result.current.id == later.id
    assert result.current.verdict == "VERIFIED"
    assert len(result.history) == 2


def test_current_selection_tiebreak_by_seq_cutoff_then_ulid() -> None:
    """Equal evaluation_time → greatest seq_cutoff wins; then greatest ULID."""
    same_time = T0

    # Build synthetic records with identical evaluation_time.
    low_cutoff = OutcomeVerdictRecord(
        id="vdt_00000000000000000000000001",
        execution_id="exc_x",
        verdict="PENDING",
        evaluation_time=same_time,
        seq_cutoff=3,
        recorded_at=same_time,
    )
    high_cutoff = OutcomeVerdictRecord(
        id="vdt_00000000000000000000000002",
        execution_id="exc_x",
        verdict="VERIFIED",
        evaluation_time=same_time,
        seq_cutoff=9,
        recorded_at=same_time,
    )
    assert select_current([low_cutoff, high_cutoff]).id == high_cutoff.id

    # Equal evaluation_time AND equal seq_cutoff → greatest ULID wins.
    ulid_a = OutcomeVerdictRecord(
        id="vdt_00000000000000000000000001",
        execution_id="exc_x",
        verdict="PENDING",
        evaluation_time=same_time,
        seq_cutoff=5,
        recorded_at=same_time,
    )
    ulid_b = OutcomeVerdictRecord(
        id="vdt_00000000000000000000000009",
        execution_id="exc_x",
        verdict="VERIFIED",
        evaluation_time=same_time,
        seq_cutoff=5,
        recorded_at=same_time,
    )
    assert select_current([ulid_a, ulid_b]).id == ulid_b.id


def test_empty_history_has_no_current() -> None:
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))
    result = writer.current(exec_id)
    assert result.current is None
    assert result.history == []


def test_no_update_or_delete_path_exposed() -> None:
    """The writer exposes append + read only — no mutate/delete API."""
    for forbidden in ("update_verdict", "delete_verdict", "upsert_verdict", "set_verdict"):
        assert not hasattr(VerdictHistoryWriter, forbidden)


def test_append_alignment_row() -> None:
    """A derived claim-alignment history row is appended."""
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))
    record = writer.append_alignment(exec_id, "OVERCLAIM")
    row = conn.execute(
        "SELECT alignment FROM claim_alignment WHERE id = ?", (record.id,)
    ).fetchone()
    assert row["alignment"] == "OVERCLAIM"
