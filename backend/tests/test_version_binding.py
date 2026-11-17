"""Task 8.2 — exactly-one-version binding and unknown/unobservable source handling."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from hauntgraph.engine.binding import (
    AmbiguousVersionBindingError,
    NoBoundVersionError,
    bind_execution_contract,
    make_absent_source_resolver,
)
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.store.repository import EvidenceRepository
from hauntgraph.store.schema import connect_memory, create_schema

from tests.trusted_fixtures import evaluate_trusted, seed_execution, trusted_observation

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
TABLES = (
    "outcome_contract",
    "contract_condition",
    "execution",
    "observation",
    "verification_finding",
)


def _db() -> sqlite3.Connection:
    conn = connect_memory()
    create_schema(conn)
    return conn


def _add_contract(conn, cid: str, version: str, source: str = "report_db.rows") -> None:
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (cid, "persist", version, NOW.isoformat()),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (f"cnd_{cid}", cid, source, '{"operator": "exists"}', 5000, 1),
    )
    conn.commit()


def _add_execution(conn, eid: str, cid: str, version: str) -> None:
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, is_fixture) VALUES (?, ?, ?, 1)",
        (eid, cid, version),
    )
    conn.commit()


def _counts(conn) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}


def test_single_bound_version_is_preserved_not_newest() -> None:
    conn = _db()
    _add_contract(conn, "ctr_v1", "1")
    _add_contract(conn, "ctr_v2", "2")  # newer version exists; must not be chosen
    _add_execution(conn, "exc_1", "ctr_v1", "1")
    contract = bind_execution_contract(conn, "exc_1")
    assert contract.id == "ctr_v1" and contract.version == "1"
    assert contract.conditions[0].observable_source == "report_db.rows"
    assert bind_execution_contract(conn, "exc_1", requested_versions=["1", "1"]).version == "1"


def test_zero_bound_versions_rejected() -> None:
    conn = _db()
    _add_contract(conn, "ctr_v1", "1")
    with pytest.raises(NoBoundVersionError):
        bind_execution_contract(conn, "exc_missing")
    _add_execution(conn, "exc_1", "ctr_v1", "1")
    with pytest.raises(NoBoundVersionError):
        bind_execution_contract(conn, "exc_1", requested_versions=[])


def test_execution_version_not_stored_is_rejected() -> None:
    conn = _db()
    _add_contract(conn, "ctr_v1", "1")
    _add_execution(conn, "exc_1", "ctr_v1", "9")  # recorded version does not exist
    with pytest.raises(NoBoundVersionError):
        bind_execution_contract(conn, "exc_1")


def test_ambiguous_versions_rejected_and_newest_not_picked() -> None:
    conn = _db()
    _add_contract(conn, "ctr_v1", "1")
    _add_contract(conn, "ctr_v2", "2")
    _add_execution(conn, "exc_1", "ctr_v1", "1")
    with pytest.raises(AmbiguousVersionBindingError):
        bind_execution_contract(conn, "exc_1", requested_versions=["1", "2"])
    # A single requested version that is not the original one is also refused.
    with pytest.raises(NoBoundVersionError):
        bind_execution_contract(conn, "exc_1", requested_versions=["2"])


def test_invalid_binding_leaves_stored_evidence_unchanged() -> None:
    conn = _db()
    _add_contract(conn, "ctr_v1", "1")
    _add_contract(conn, "ctr_v2", "2")
    _add_execution(conn, "exc_1", "ctr_v1", "1")
    before = _counts(conn)
    rows_before = conn.execute("SELECT * FROM execution").fetchall()
    for call in (
        lambda: bind_execution_contract(conn, "nope"),
        lambda: bind_execution_contract(conn, "exc_1", requested_versions=["1", "2"]),
        lambda: bind_execution_contract(conn, "exc_1", requested_versions=[]),
    ):
        with pytest.raises(ValueError):
            call()
    assert _counts(conn) == before
    assert conn.execute("SELECT * FROM execution").fetchall() == rows_before
    assert not conn.in_transaction


def _cond(source: str) -> ContractCondition:
    return ContractCondition(
        id="cnd_target", observable_source=source, predicate=Predicate(operator="exists")
    )


def test_resolver_flags_unknown_and_unavailable_sources() -> None:
    resolver = make_absent_source_resolver({"a", "b"}, unavailable_sources={"b"})
    assert resolver(_cond("a")) is False
    assert resolver(_cond("b")) is True  # known but unavailable
    assert resolver(_cond("zzz")) is True  # unknown


def test_absent_source_is_unknown_never_satisfied_or_violated() -> None:
    resolver = make_absent_source_resolver({"known"})
    cond = _cond("not_observable")
    # Even a positive on file cannot satisfy a condition whose source is unobservable.
    positive = Observation(
        execution_id="exc_1",
        condition_id="cnd_target",
        source="independent",
        observation_type="positive",
        capture_ts=NOW - timedelta(seconds=5),
        ingestion_seq=1,
        ingestion_ts=NOW,
        classification="Recorded_Fact",
    )
    for evidence in ([], [positive]):
        open_res = evaluate_condition(
            cond, evidence, NOW, 100, NOW + timedelta(seconds=5), references_absent_source=resolver
        )
        expired_res = evaluate_condition(
            cond, evidence, NOW, 100, NOW - timedelta(seconds=1), references_absent_source=resolver
        )
        assert open_res.result == "PENDING"
        assert expired_res.result == "INCONCLUSIVE"
    # An observable source still evaluates normally (given genuinely trusted evidence).
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
    try:
        known = _cond("known")
        trusted = trusted_observation(
            repo, seed_execution(repo, known), known, "positive", NOW - timedelta(seconds=5)
        )
        ok = evaluate_trusted(
            repo,
            known,
            [trusted],
            NOW,
            repo.committed_seq_cutoff(),
            NOW + timedelta(seconds=5),
            references_absent_source=resolver,
        )
        assert ok.result == "SATISFIED"
    finally:
        repo.close()
