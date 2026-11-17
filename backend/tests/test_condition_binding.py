"""Preflight 2: checker queries are bound to the ContractCondition predicate.

The binding digest names ONE proposition (condition id, contract version,
observable source, predicate operator, predicate expected). Observations with
different bindings never share an identity, so they can never be an
irreconcilable contradiction.
"""

from __future__ import annotations

import inspect
import sqlite3
from collections.abc import Iterator

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    TrustedProvenanceIdentity,
    condition_binding_digest,
    is_irreconcilable,
)
from hauntgraph.faultlab import IndependentChecker, RunReportDB
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given, settings
from hypothesis import strategies as st

WINDOW_MS = 5000
COND_ID = "cnd_bind"
SOURCE = "report_db.rows"


def _cond(operator="equals", expected="alpha", cond_id=COND_ID, source=SOURCE) -> ContractCondition:
    return ContractCondition(
        id=cond_id,
        observable_source=source,
        predicate=Predicate(operator=operator, expected=expected),
    )


@pytest.fixture
def lab() -> Iterator[tuple[RunReportDB, ManualClock, EvidenceRepository, str]]:
    clock = ManualClock()
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        conn = repo.connection
        contract_id, exe = new_contract_id(), new_id("exc_")
        conn.execute(
            "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
            (contract_id, "c", "1", "2025-01-01T12:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
            "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
            (COND_ID, contract_id, SOURCE, '{"operator": "exists"}', WINDOW_MS, 1),
        )
        conn.execute(
            "INSERT INTO execution (id, contract_id, contract_version, scenario, "
            "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
            (exe, contract_id, "1", "s", "buggy", 1),
        )
        conn.commit()
        yield db, clock, repo, exe
        repo.close()


def _add_row(db: RunReportDB, content: str) -> None:
    with sqlite3.connect(db.path) as conn:
        conn.execute(
            "INSERT INTO report (content, created_at) VALUES (?, ?)", (content, f"t-{content}")
        )


def _run(db, repo, clock, exe, cond, version="1", start=None) -> Observation:
    checker = IndependentChecker(
        db=db, repo=repo, clock=clock, condition=cond, contract_version=version
    )
    return checker.check(execution_id=exe, window_start=start or clock.now(), window_ms=WINDOW_MS)


# -- digest ----------------------------------------------------------------
def test_digest_is_deterministic_and_independent_of_dict_ordering() -> None:
    a = ContractCondition.model_validate(
        {
            "id": COND_ID,
            "observable_source": SOURCE,
            "predicate": {"operator": "equals", "expected": "alpha"},
        }
    )
    b = ContractCondition.model_validate(
        {
            "predicate": {"expected": "alpha", "operator": "equals"},
            "observable_source": SOURCE,
            "id": COND_ID,
            "required": True,
            "observation_window_ms": 5000,
        }
    )
    d = condition_binding_digest(a, "1")
    assert d == condition_binding_digest(b, "1") == condition_binding_digest(a, "1")
    assert len(d) == 64 and int(d, 16) >= 0


@pytest.mark.parametrize(
    "other",
    [
        (_cond(expected="beta"), "1"),
        (_cond(operator="not_equals"), "1"),
        (_cond(cond_id="cnd_other"), "1"),
        (_cond(source="other.source"), "1"),
        (_cond(), "2"),
    ],
)
def test_changing_any_digested_field_changes_the_binding(other) -> None:
    assert condition_binding_digest(_cond(), "1") != condition_binding_digest(*other)


def test_description_is_not_part_of_the_binding() -> None:
    c = _cond()
    d = c.model_copy(deep=True)
    d.predicate.description = "display text only"
    assert condition_binding_digest(c, "1") == condition_binding_digest(d, "1")


@settings(max_examples=40, deadline=None)
@given(
    exp1=st.text(max_size=8),
    exp2=st.text(max_size=8),
    v1=st.text(min_size=1, max_size=4),
    v2=st.text(min_size=1, max_size=4),
)
def test_property_binding_equal_iff_digested_fields_equal(exp1, exp2, v1, v2) -> None:
    same = condition_binding_digest(_cond(expected=exp1), v1) == condition_binding_digest(
        _cond(expected=exp2), v2
    )
    assert same == ((exp1, v1) == (exp2, v2))


# -- checker binding -------------------------------------------------------
def test_check_accepts_no_per_call_query_or_condition() -> None:
    params = inspect.signature(IndependentChecker.check).parameters
    assert "expected_content" not in params and "condition_id" not in params


def test_observation_carries_binding_and_condition_id_from_bound_condition(lab) -> None:
    db, clock, repo, exe = lab
    cond = _cond()
    _add_row(db, "alpha")
    obs = _run(db, repo, clock, exe, cond)
    assert obs.observation_type == "positive"
    assert obs.condition_id == COND_ID
    assert obs.condition_binding == condition_binding_digest(cond, "1")
    assert repo.get_observation(obs.id).condition_binding == obs.condition_binding
    assert repo.provenance_verifier().verify(repo.get_observation(obs.id))


def test_checker_ignores_later_mutation_of_the_condition_object(lab) -> None:
    db, clock, repo, exe = lab
    cond = _cond(expected="alpha")
    checker = IndependentChecker(
        db=db, repo=repo, clock=clock, condition=cond, contract_version="1"
    )
    bound = checker.condition_binding
    cond.predicate.expected = "beta"  # caller mutates its own object
    _add_row(db, "alpha")
    obs = checker.check(execution_id=exe, window_start=clock.now(), window_ms=WINDOW_MS)
    assert obs.observation_type == "positive"  # still evaluates "alpha"
    assert obs.condition_binding == bound != condition_binding_digest(cond, "1")


def test_equals_vs_exists_evaluate_the_bound_predicate(lab) -> None:
    db, clock, repo, exe = lab
    _add_row(db, "alpha")
    assert _run(db, repo, clock, exe, _cond("exists", None)).observation_type == "positive"
    assert _run(db, repo, clock, exe, _cond("equals", "alpha")).observation_type == "positive"
    assert (
        _run(db, repo, clock, exe, _cond("equals", "beta")).observation_type
        == "provisional_negative"
    )


@pytest.mark.parametrize(
    ("operator", "expected"),
    [
        ("not_exists", None),
        ("not_equals", "alpha"),
        ("greater_than", 3),
        ("less_than", 3),
        ("equals", 5),  # non-string expected cannot be compared to row content
        ("equals", None),
    ],
)
def test_unsupported_predicate_is_checker_error_never_a_guess(lab, operator, expected) -> None:
    db, clock, repo, exe = lab
    _add_row(db, "alpha")
    obs = _run(db, repo, clock, exe, _cond(operator, expected))
    assert obs.observation_type == "checker_error"
    assert obs.payload["note"] == "unsupported predicate"
    assert obs.producer_id is None and obs.condition_binding is None  # untagged path


# -- identity / conflict ---------------------------------------------------
def test_contract_version_change_is_a_different_proposition_not_a_conflict(lab) -> None:
    db, clock, repo, exe = lab
    start = clock.now()
    clock.advance(WINDOW_MS)
    _add_row(db, "alpha")
    cond = _cond("equals", "alpha")
    p = _run(db, repo, clock, exe, cond, version="1", start=start)
    n = _run(db, repo, clock, exe, _cond("equals", "beta"), version="2", start=start)
    assert n.observation_type == "authoritative_negative"
    assert p.snapshot_id == n.snapshot_id and p.condition_binding != n.condition_binding
    ident = TrustedProvenanceIdentity(repo.provenance_verifier())
    assert not is_irreconcilable(p, n, cond, ident)
    # Same predicate, only the version differs: still different bindings.
    n2 = _run(db, repo, clock, exe, cond, version="2", start=start)
    assert n2.condition_binding != p.condition_binding
    assert ident(p) != ident(n2)


def test_same_binding_different_committed_state_is_temporal_not_conflict(lab) -> None:
    db, clock, repo, exe = lab
    cond = _cond("equals", "alpha")
    start = clock.now()
    clock.advance(WINDOW_MS)
    n = _run(db, repo, clock, exe, cond, start=start)  # absent at deadline
    _add_row(db, "alpha")  # row appears later
    p = _run(db, repo, clock, exe, cond, start=start)
    assert (n.observation_type, p.observation_type) == ("authoritative_negative", "positive")
    assert n.condition_binding == p.condition_binding and n.snapshot_id != p.snapshot_id
    assert not is_irreconcilable(p, n, cond, TrustedProvenanceIdentity(repo.provenance_verifier()))


def test_forged_or_stripped_binding_invalidates_the_mac(lab) -> None:
    db, clock, repo, exe = lab
    _add_row(db, "alpha")
    good = _run(db, repo, clock, exe, _cond())
    verifier = repo.provenance_verifier()
    ident = TrustedProvenanceIdentity(verifier)
    forged = condition_binding_digest(_cond(expected="beta"), "1")
    assert verifier.verify(good) and ident(good) is not None
    assert not verifier.verify(good.model_copy(update={"condition_binding": forged}))
    assert ident(good.model_copy(update={"condition_binding": forged})) is None
    assert ident(good.model_copy(update={"condition_binding": None})) is None


def test_generic_path_cannot_supply_a_binding(lab) -> None:
    db, clock, repo, exe = lab
    stored = repo.insert_observation(
        Observation(
            execution_id=exe,
            condition_id=COND_ID,
            source="client",
            observation_type="positive",
            capture_ts=clock.now(),
            ingestion_seq=0,
            ingestion_ts=clock.now(),
            classification="Recorded_Fact",
            condition_binding=condition_binding_digest(_cond(), "1"),
        )
    )
    assert stored.condition_binding is None
    assert repo.get_observation(stored.id).condition_binding is None


def test_partial_tag_with_null_binding_is_rejected_by_schema(lab) -> None:
    _db, _clock, repo, exe = lab
    with pytest.raises(sqlite3.IntegrityError):
        repo.connection.execute(
            "INSERT INTO observation (id, execution_id, condition_id, source, observation_type, "
            "capture_ts, ingestion_seq, ingestion_ts, is_fixture, timestamp_trusted, "
            "classification, status, payload_json, producer_id, source_of_truth_id, "
            "snapshot_id, condition_binding, provenance_mac) "
            "VALUES ('obs_x', ?, ?, 's', 'positive', 't', 99, 't', 0, 1, 'Recorded_Fact', "
            "'active', '{}', 'p', 's', 'snap', NULL, 'mac')",
            (exe, COND_ID),
        )
