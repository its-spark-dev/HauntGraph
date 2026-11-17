"""Append-only verdict/alignment history writer + current selection (Task 5.1).

This module owns the **immutable, append-only** persistence of
:class:`~hauntgraph.models.evidence.OutcomeVerdictRecord` and
:class:`~hauntgraph.models.evidence.ClaimAlignmentRecord` rows, plus the
deterministic selection of the single *current* verdict from the history.

Per the approved design:

* Each evaluation **appends exactly one** ``outcome_verdict`` row (and a derived
  ``claim_alignment`` row), stamped with the LOGICAL ``evaluation_time`` and the
  committed ``seq_cutoff`` — the evidence-visibility boundary ACTUALLY used for
  that evaluation (tied to Preflight Correction #1's committed boundary).
* There is **no update or delete path**. A prior row is never rewritten; a
  reassessment only adds a new row, so history stays a truthful audit trail.
* The **current verdict** is selected deterministically from the immutable
  history as the row with the greatest logical ``evaluation_time``, tie-broken
  by the greatest ``seq_cutoff``, then by the greatest row ULID (``vdt_<ulid>``).

Scope note: this is the history WRITER + current-selection ONLY. It does NOT
compute the verdict ALGORITHM (per-condition evaluation / aggregation) — that is
Tasks 6/7. Callers (and tests) supply the already-decided verdict + alignment
and the ``(evaluation_time, seq_cutoff)`` the evaluation used.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from hauntgraph.engine.clock import RealTimeClock, VirtualClock
from hauntgraph.models.enums import ClaimAlignment, PerConditionResult, Verdict
from hauntgraph.models.evidence import ClaimAlignmentRecord, OutcomeVerdictRecord


@dataclass(frozen=True)
class VerdictHistory:
    """Result of a current-verdict selection: the current row + full history."""

    #: The deterministically selected current verdict row (``None`` if empty).
    current: OutcomeVerdictRecord | None
    #: The full immutable history, oldest-first by append order.
    history: list[OutcomeVerdictRecord]


class VerdictHistoryWriter:
    """Append-only writer over ``outcome_verdict`` / ``claim_alignment``.

    Holds a SQLite connection (the repository's connection, or a bare schema
    connection in tests) and a Virtual_Clock used only to stamp the append-only
    ``recorded_at`` history marker. Exposes append + read, never update/delete.
    """

    def __init__(self, conn: sqlite3.Connection, clock: VirtualClock | None = None) -> None:
        self._conn = conn
        self._clock: VirtualClock = clock if clock is not None else RealTimeClock()

    def append_verdict(
        self,
        execution_id: str,
        verdict: Verdict,
        per_condition: dict[str, PerConditionResult],
        *,
        evaluation_time: datetime,
        seq_cutoff: int,
    ) -> OutcomeVerdictRecord:
        """Append one immutable verdict row stamped with ``(evaluation_time, seq_cutoff)``.

        The ``seq_cutoff`` recorded is the committed evidence-visibility boundary
        actually used for the evaluation (Preflight Correction #1). Returns the
        appended record. There is no update/delete counterpart.

        If the connection already has an open transaction, the append JOINS it
        (the outer owner commits or rolls back); otherwise it runs in its own
        ``BEGIN IMMEDIATE`` transaction.
        """
        record = OutcomeVerdictRecord(
            execution_id=execution_id,
            verdict=verdict,
            per_condition=per_condition,
            evaluation_time=evaluation_time,
            seq_cutoff=seq_cutoff,
            recorded_at=self._clock.now(),
        )
        owned = not self._conn.in_transaction
        if owned:
            self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(
                "INSERT INTO outcome_verdict "
                "(id, execution_id, verdict, per_condition_json, "
                " evaluation_time, seq_cutoff, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.execution_id,
                    record.verdict,
                    json.dumps(record.per_condition),
                    record.evaluation_time.isoformat(),
                    record.seq_cutoff,
                    record.recorded_at.isoformat(),
                ),
            )
            if owned:
                self._conn.commit()
        except Exception:
            if owned:
                self._conn.rollback()
            raise
        return record

    def append_alignment(
        self, execution_id: str, alignment: ClaimAlignment
    ) -> ClaimAlignmentRecord:
        """Append one immutable derived claim-alignment history row.

        Derived after and independently of the verdict; never feeds it.
        """
        record = ClaimAlignmentRecord(
            execution_id=execution_id,
            alignment=alignment,
            recorded_at=self._clock.now(),
        )
        owned = not self._conn.in_transaction
        if owned:
            self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(
                "INSERT INTO claim_alignment (id, execution_id, alignment, recorded_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    record.id,
                    record.execution_id,
                    record.alignment,
                    record.recorded_at.isoformat(),
                ),
            )
            if owned:
                self._conn.commit()
        except Exception:
            if owned:
                self._conn.rollback()
            raise
        return record

    def history(self, execution_id: str) -> list[OutcomeVerdictRecord]:
        """Return the full immutable verdict history, oldest-first by append.

        Ordered by the append-only ``recorded_at`` then row id, so the natural
        append order is preserved regardless of ``evaluation_time`` ties.
        """
        rows = self._conn.execute(
            "SELECT * FROM outcome_verdict WHERE execution_id = ? "
            "ORDER BY recorded_at ASC, id ASC",
            (execution_id,),
        ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def current(self, execution_id: str) -> VerdictHistory:
        """Return ``{current, history}`` with deterministic current selection.

        The current verdict is the history row with the greatest logical
        ``evaluation_time``, tie-broken by the greatest ``seq_cutoff``, then by
        the greatest row ULID. The full history is returned unchanged alongside.
        """
        history = self.history(execution_id)
        current = select_current(history)
        return VerdictHistory(current=current, history=history)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> OutcomeVerdictRecord:
        return OutcomeVerdictRecord(
            id=row["id"],
            execution_id=row["execution_id"],
            verdict=row["verdict"],
            per_condition=json.loads(row["per_condition_json"]),
            evaluation_time=datetime.fromisoformat(row["evaluation_time"]),
            seq_cutoff=row["seq_cutoff"],
            recorded_at=datetime.fromisoformat(row["recorded_at"]),
        )


def select_current(history: list[OutcomeVerdictRecord]) -> OutcomeVerdictRecord | None:
    """Select the current verdict from an immutable history (pure function).

    Deterministic order: greatest logical ``evaluation_time``, then greatest
    ``seq_cutoff``, then greatest row ULID (``vdt_<ulid>``). Returns ``None`` for
    an empty history. Does not mutate the input.
    """
    if not history:
        return None
    return max(history, key=lambda r: (r.evaluation_time, r.seq_cutoff, r.id))


__all__ = [
    "VerdictHistory",
    "VerdictHistoryWriter",
    "select_current",
]
