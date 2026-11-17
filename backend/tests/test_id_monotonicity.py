"""Regression: ids minted in one process are strictly increasing.

Alignment de-duplication, ``select_latest_alignment`` (greatest ``recorded_at``,
then greatest ULID) and the ``select_current`` verdict tie-break rely on this.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter
from hauntgraph.models.ids import (
    new_claim_alignment_id,
    new_contract_id,
    new_execution_id,
    new_observation_id,
    new_outcome_verdict_id,
    new_verification_finding_id,
)
from hauntgraph.store.schema import connect_memory, create_schema

T0 = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "mint",
    [
        new_claim_alignment_id,
        new_outcome_verdict_id,
        new_execution_id,
        new_observation_id,
        new_verification_finding_id,
    ],
)
def test_ids_strictly_increasing_and_unique(mint) -> None:
    ids = [mint() for _ in range(5000)]
    assert all(a < b for a, b in zip(ids, ids[1:], strict=False))
    assert len(set(ids)) == len(ids)


def test_alignment_a_b_a_resolves_to_last_without_clock_advance() -> None:
    conn = connect_memory()
    create_schema(conn)
    contract_id, execution_id = new_contract_id(), new_execution_id()
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", T0.isoformat()),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "s", "buggy", 1),
    )
    conn.commit()
    writer = VerdictHistoryWriter(conn, clock=ManualClock(start=T0))  # never advanced

    appended = [
        writer.append_alignment(execution_id, "MATCH"),
        writer.append_alignment(execution_id, "OVERCLAIM"),
        writer.append_alignment(execution_id, "MATCH"),
    ]
    assert len({r.recorded_at for r in appended}) == 1  # clock really did not move
    latest = select_latest_alignment(appended)
    assert latest is not None
    assert latest.id == appended[-1].id
    assert latest.alignment == "MATCH"
