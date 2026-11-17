"""Task 5.2 — deterministic current-verdict selection acceptance tests.

Task 5.2 REUSES the implementation already delivered by Task 5.1 in
``hauntgraph.engine.history`` (``select_current()`` + ``VerdictHistoryWriter``
returning a ``VerdictHistory(current, history)``). This file does NOT introduce
a second implementation — it exercises the existing one through a real DB to
prove the 5.2 acceptance contract:

* greatest logical ``evaluation_time`` wins;
* greatest committed ``seq_cutoff`` breaks an ``evaluation_time`` tie;
* greatest row ULID (``vdt_`` id) is the FINAL deterministic tie-break when both
  ``evaluation_time`` and ``seq_cutoff`` tie;
* earlier verdict rows remain IMMUTABLE (byte-for-byte) after a later
  reassessment is appended;
* a later reassessment changes ``current`` but never the historical rows;
* the result exposes ``{current, history}`` (a ``VerdictHistory`` with both).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import (
    VerdictHistory,
    VerdictHistoryWriter,
    select_current,
)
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


def _writer() -> tuple[VerdictHistoryWriter, sqlite3.Connection, str]:
    conn = connect_memory()
    create_schema(conn)
    exec_id = _seed_execution(conn)
    return VerdictHistoryWriter(conn, clock=ManualClock(start=T0)), conn, exec_id


def test_greatest_evaluation_time_wins() -> None:
    """Current = the row with the greatest logical evaluation_time."""
    writer, _conn, exec_id = _writer()

    writer.append_verdict(
        exec_id, "INCONCLUSIVE", {"cnd_1": "INCONCLUSIVE"}, evaluation_time=T0, seq_cutoff=5
    )
    # Earlier evaluation_time but a much higher seq_cutoff must still LOSE to a
    # later evaluation_time — evaluation_time dominates seq_cutoff.
    newest = writer.append_verdict(
        exec_id,
        "VERIFIED",
        {"cnd_1": "SATISFIED"},
        evaluation_time=T0 + timedelta(seconds=10),
        seq_cutoff=1,
    )
    result = writer.current(exec_id)
    assert result.current is not None
    assert result.current.id == newest.id
    assert result.current.verdict == "VERIFIED"


def test_seq_cutoff_breaks_evaluation_time_tie() -> None:
    """Equal evaluation_time → greatest committed seq_cutoff wins."""
    writer, _conn, exec_id = _writer()

    writer.append_verdict(exec_id, "PENDING", {}, evaluation_time=T0, seq_cutoff=3)
    higher = writer.append_verdict(exec_id, "VERIFIED", {}, evaluation_time=T0, seq_cutoff=11)
    result = writer.current(exec_id)
    assert result.current is not None
    assert result.current.id == higher.id
    assert result.current.seq_cutoff == 11


def test_row_ulid_is_final_tiebreak_when_time_and_cutoff_tie() -> None:
    """Equal evaluation_time AND seq_cutoff → greatest row ULID (vdt_ id) wins.

    Exercises the pure selector with controlled ULIDs so the FINAL tie-break is
    unambiguous and deterministic.
    """
    same_time = T0
    smaller_ulid = OutcomeVerdictRecord(
        id="vdt_00000000000000000000000001",
        execution_id="exc_tie",
        verdict="PENDING",
        evaluation_time=same_time,
        seq_cutoff=7,
        recorded_at=same_time,
    )
    greater_ulid = OutcomeVerdictRecord(
        id="vdt_0000000000000000000000000Z",
        execution_id="exc_tie",
        verdict="VERIFIED",
        evaluation_time=same_time,
        seq_cutoff=7,
        recorded_at=same_time,
    )
    # Order of input must not matter; the greatest ULID always wins the tie.
    assert select_current([smaller_ulid, greater_ulid]).id == greater_ulid.id
    assert select_current([greater_ulid, smaller_ulid]).id == greater_ulid.id


def test_earlier_rows_immutable_after_later_reassessment() -> None:
    """Earlier verdict rows are byte-for-byte unchanged after a later append."""
    writer, conn, exec_id = _writer()

    first = writer.append_verdict(
        exec_id, "INCONCLUSIVE", {"cnd_1": "INCONCLUSIVE"}, evaluation_time=T0, seq_cutoff=4
    )
    second = writer.append_verdict(
        exec_id,
        "PENDING",
        {"cnd_1": "PENDING"},
        evaluation_time=T0 + timedelta(seconds=2),
        seq_cutoff=6,
    )
    snapshot = {r["id"]: r for r in _raw_rows(conn, exec_id)}

    # A later reassessment appends a THIRD row.
    writer.append_verdict(
        exec_id,
        "VERIFIED",
        {"cnd_1": "SATISFIED"},
        evaluation_time=T0 + timedelta(seconds=9),
        seq_cutoff=12,
    )

    after = {r["id"]: r for r in _raw_rows(conn, exec_id)}
    # Both earlier rows persist, each byte-for-byte identical to its snapshot.
    assert after[first.id] == snapshot[first.id]
    assert after[second.id] == snapshot[second.id]


def test_later_reassessment_changes_current_but_not_history_rows() -> None:
    """A later reassessment flips `current` while leaving historical rows intact."""
    writer, conn, exec_id = _writer()

    first = writer.append_verdict(
        exec_id, "INCONCLUSIVE", {"cnd_1": "INCONCLUSIVE"}, evaluation_time=T0, seq_cutoff=2
    )
    before = writer.current(exec_id)
    assert before.current is not None
    assert before.current.id == first.id  # only row → it is current
    first_row_before = next(r for r in _raw_rows(conn, exec_id) if r["id"] == first.id)

    # Late in-window reassessment appends a VERIFIED row over the earlier one.
    verified = writer.append_verdict(
        exec_id,
        "VERIFIED",
        {"cnd_1": "SATISFIED"},
        evaluation_time=T0 + timedelta(seconds=5),
        seq_cutoff=8,
    )

    after = writer.current(exec_id)
    assert after.current is not None
    # current now points at the appended VERIFIED row...
    assert after.current.id == verified.id
    assert after.current.verdict == "VERIFIED"
    # ...but the earlier row is still present and unchanged.
    first_row_after = next(r for r in _raw_rows(conn, exec_id) if r["id"] == first.id)
    assert first_row_after == first_row_before
    assert any(r.id == first.id and r.verdict == "INCONCLUSIVE" for r in after.history)


def test_result_exposes_current_and_history() -> None:
    """The selection result is a VerdictHistory exposing both current and history."""
    writer, _conn, exec_id = _writer()

    writer.append_verdict(exec_id, "PENDING", {}, evaluation_time=T0, seq_cutoff=1)
    writer.append_verdict(
        exec_id, "VERIFIED", {}, evaluation_time=T0 + timedelta(seconds=3), seq_cutoff=4
    )

    result = writer.current(exec_id)
    assert isinstance(result, VerdictHistory)
    # Both facets are present: a single current row plus the full history.
    assert result.current is not None
    assert len(result.history) == 2
    # history is oldest-first; current is the newest by the selection order.
    assert result.history[0].verdict == "PENDING"
    assert result.current.verdict == "VERIFIED"
    assert result.current is select_current(result.history) or (
        result.current.id == select_current(result.history).id
    )
