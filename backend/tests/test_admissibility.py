"""Task 4.2 — as-of admissibility filtering (engine/admissibility.py).

An Observation is admissible for an evaluation at logical ``now`` and committed
boundary ``seq_cutoff`` iff ALL hold: capture_ts <= now; ingestion_seq <=
seq_cutoff; condition relevance; status (as-of) active at the cutoff;
timestamp_trusted. The wall-clock ``audit_ts`` is never consulted.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from hauntgraph.engine.admissibility import (
    admissible,
    committed_seq_cutoff,
    filter_admissible,
    repository_status_as_of,
)
from hauntgraph.engine.clock import ManualClock
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(seconds=10)
LATER = NOW + timedelta(seconds=10)
EXECUTION_ID_PREFIX = "exc_"


def _condition() -> ContractCondition:
    return ContractCondition(
        id="cnd_target",
        observable_source="report_db.rows",
        predicate=Predicate(operator="exists"),
    )


def _obs(**overrides) -> Observation:
    base = dict(
        execution_id="exc_1",
        condition_id="cnd_target",
        source="independent",
        observation_type="positive",
        capture_ts=EARLIER,
        ingestion_seq=1,
        ingestion_ts=EARLIER,
        classification="Recorded_Fact",
        timestamp_trusted=True,
        status="active",
    )
    base.update(overrides)
    return Observation(**base)


def test_admissible_happy_path() -> None:
    cond = _condition()
    assert admissible(_obs(), cond, NOW, seq_cutoff=5) is True


def test_future_capture_excluded() -> None:
    """capture_ts > now (logical future) is excluded."""
    cond = _condition()
    assert admissible(_obs(capture_ts=LATER), cond, NOW, seq_cutoff=5) is False


def test_ingestion_seq_above_cutoff_excluded() -> None:
    """ingestion_seq > seq_cutoff (not yet visible) is excluded."""
    cond = _condition()
    assert admissible(_obs(ingestion_seq=6), cond, NOW, seq_cutoff=5) is False
    # Exactly at the cutoff is admissible (<=).
    assert admissible(_obs(ingestion_seq=5), cond, NOW, seq_cutoff=5) is True


def test_not_yet_committed_seq_never_admissible_at_earlier_cutoff() -> None:
    """A later-ingested obs is never admissible at an earlier evaluation cutoff."""
    cond = _condition()
    late = _obs(ingestion_seq=10)
    # At an earlier cutoff it is invisible...
    assert admissible(late, cond, LATER, seq_cutoff=3) is False
    # ...and becomes admissible only once the cutoff reaches its seq.
    assert admissible(late, cond, LATER, seq_cutoff=10) is True


def test_untrusted_timestamp_excluded() -> None:
    cond = _condition()
    assert admissible(_obs(timestamp_trusted=False), cond, NOW, seq_cutoff=5) is False


def test_wrong_condition_excluded() -> None:
    cond = _condition()
    assert admissible(_obs(condition_id="cnd_other"), cond, NOW, seq_cutoff=5) is False


def test_non_active_status_excluded_without_resolver() -> None:
    cond = _condition()
    assert admissible(_obs(status="superseded"), cond, NOW, seq_cutoff=5) is False
    assert admissible(_obs(status="absent"), cond, NOW, seq_cutoff=5) is False


def test_audit_ts_never_consulted() -> None:
    """A divergent wall-clock audit_ts does not change admissibility."""
    cond = _condition()
    # audit_ts far in the future relative to `now` — must be ignored entirely.
    weird_audit = _obs(audit_ts=datetime(2099, 1, 1, tzinfo=UTC))
    assert admissible(weird_audit, cond, NOW, seq_cutoff=5) is True
    # audit_ts in the distant past — also ignored.
    weird_audit2 = _obs(audit_ts=datetime(1971, 1, 1, tzinfo=UTC))
    assert admissible(weird_audit2, cond, NOW, seq_cutoff=5) is True


def test_filter_admissible_preserves_order() -> None:
    cond = _condition()
    a = _obs(ingestion_seq=1)
    b = _obs(ingestion_seq=6)  # excluded at cutoff 5
    c = _obs(ingestion_seq=2)
    result = filter_admissible([a, b, c], cond, NOW, seq_cutoff=5)
    assert result == [a, c]


# --- as-of status via the Task 3.3 supersession boundary (integration) ------


def _seed_parents(conn: sqlite3.Connection) -> dict[str, str]:
    contract_id = new_contract_id()
    condition_id = "cnd_target"
    execution_id = new_id(EXECUTION_ID_PREFIX)
    ts = NOW.isoformat()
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


def test_asof_status_respects_supersession_boundary() -> None:
    """A row superseded AFTER the cutoff is still admissible as-of that cutoff."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    cond = _condition()

    stored = repo.insert_observation(
        Observation(
            execution_id=ids["execution_id"],
            condition_id="cnd_target",
            source="independent",
            observation_type="positive",
            capture_ts=EARLIER,
            ingestion_seq=0,
            ingestion_ts=EARLIER,
            classification="Recorded_Fact",
        )
    )
    original_seq = stored.ingestion_seq
    boundary = repo.supersede_observation(stored.id, new_status="superseded")

    resolver = repository_status_as_of(repo)
    reloaded = repo.get_observation(stored.id)  # status column now 'superseded'

    # As-of a cutoff BEFORE the supersession boundary: still active → admissible.
    assert admissible(reloaded, cond, LATER, original_seq, status_as_of=resolver) is True
    # As-of a cutoff AT/AFTER the boundary: superseded → NOT admissible.
    assert admissible(reloaded, cond, LATER, boundary, status_as_of=resolver) is False
    repo.close()


def test_committed_seq_cutoff_helper() -> None:
    """committed_seq_cutoff returns the max committed ingestion_seq."""
    repo = EvidenceRepository.open_memory(clock=ManualClock())
    ids = _seed_parents(repo.connection)
    for _ in range(3):
        repo.insert_observation(
            Observation(
                execution_id=ids["execution_id"],
                condition_id="cnd_target",
                source="independent",
                observation_type="positive",
                capture_ts=EARLIER,
                ingestion_seq=0,
                ingestion_ts=EARLIER,
                classification="Recorded_Fact",
            )
        )
    assert committed_seq_cutoff(repo) == 3
    repo.close()
