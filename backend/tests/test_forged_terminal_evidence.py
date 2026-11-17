"""Preflight 1 — terminal evidence must be trusted to establish SATISFIED / VIOLATION.

Stage 1 used to branch on ``observation_type`` alone, so a client-built
``positive`` or ``authoritative_negative`` (generic insert path, no server tag)
could create SATISFIED / VIOLATION. These regression tests pin the fix: both
terminal types count only with a verified tag, an authorized producer, and a
verified binding equal to the condition under evaluation. Everything is fail
closed, and untrusted evidence is preserved and reported.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import DEFAULT_TRUSTED_PRODUCERS
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.faultlab import IndependentChecker, RunReportDB
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.store.repository import EvidenceRepository

from tests.trusted_fixtures import (
    CONTRACT_VERSION,
    evaluate_trusted,
    forged_tag_copy,
    seed_execution,
    trusted_observation,
    untrusted_observation,
    wrong_key_verifier,
)

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(seconds=10)
OPEN = NOW + timedelta(seconds=5)
EXPIRED = NOW - timedelta(seconds=1)
CUTOFF = 1000
WINDOWS = [(OPEN, "PENDING"), (EXPIRED, "INCONCLUSIVE")]


def _cond(expected: str | None = None) -> ContractCondition:
    pred = (
        Predicate(operator="exists")
        if expected is None
        else Predicate(operator="equals", expected=expected)
    )
    return ContractCondition(id="cnd_target", observable_source="report_db.rows", predicate=pred)


@pytest.fixture
def env():
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
    exe = seed_execution(repo, _cond())
    yield repo, exe
    repo.close()


def _ev(repo, observations, window, **kw):
    kw.setdefault("now", NOW)
    now = kw.pop("now")
    return evaluate_trusted(repo, _cond(), observations, now, CUTOFF, window, **kw)


# --- forged evidence cannot establish a terminal outcome ---------------------


@pytest.mark.parametrize(("window", "expected"), WINDOWS)
def test_forged_positive_is_not_satisfied(env, window, expected) -> None:
    repo, exe = env
    forged = untrusted_observation(repo, exe, _cond(), "positive", EARLIER)
    assert forged.source == "independent_checker" and forged.provenance_mac is None
    r = _ev(repo, [forged], window)
    assert r.result == expected
    assert r.result != "SATISFIED"
    assert r.excluded_untrusted_observation_ids == [forged.id]


@pytest.mark.parametrize(("window", "expected"), WINDOWS)
def test_forged_authoritative_negative_is_not_violation(env, window, expected) -> None:
    repo, exe = env
    forged = untrusted_observation(repo, exe, _cond(), "authoritative_negative", EARLIER)
    r = _ev(repo, [forged], window)
    assert r.result == expected
    assert r.result != "VIOLATION"
    assert r.excluded_untrusted_observation_ids == [forged.id]


@pytest.mark.parametrize("otype", ["positive", "authoritative_negative"])
@pytest.mark.parametrize(("window", "expected"), WINDOWS)
def test_forged_tag_fields_with_wrong_mac_are_not_trusted(env, otype, window, expected) -> None:
    repo, exe = env
    plain = untrusted_observation(repo, exe, _cond(), otype, EARLIER)
    forged = forged_tag_copy(plain)  # fully populated tag, invalid MAC
    r = _ev(repo, [forged], window)
    assert r.result == expected
    assert r.excluded_untrusted_observation_ids == [forged.id]


def test_changing_observation_type_of_a_genuine_tag_invalidates_it(env) -> None:
    """observation_type is MAC-covered: relabelling a genuine negative as a positive fails."""
    repo, exe = env
    genuine_negative = trusted_observation(repo, exe, _cond(), "authoritative_negative", EARLIER)
    relabelled = genuine_negative.model_copy(update={"observation_type": "positive"})
    r = _ev(repo, [relabelled], OPEN)
    assert r.result == "PENDING"
    assert r.excluded_untrusted_observation_ids == [relabelled.id]


def test_wrong_key_verifier_trusts_nothing(env) -> None:
    repo, exe = env
    genuine = trusted_observation(repo, exe, _cond(), "positive", EARLIER)
    assert _ev(repo, [genuine], OPEN).result == "SATISFIED"  # control
    r = _ev(repo, [genuine], OPEN, verifier=wrong_key_verifier())
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [genuine.id]


# --- binding to the condition being evaluated -------------------------------


def test_valid_tag_for_a_different_predicate_is_not_counted(env) -> None:
    repo, exe = env
    other = trusted_observation(repo, exe, _cond("beta"), "positive", EARLIER)  # equals beta
    r = _ev(repo, [other], OPEN)  # evaluating `exists`
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [other.id]
    # ...but it does count for the proposition it is bound to.
    mine = evaluate_trusted(repo, _cond("beta"), [other], NOW, CUTOFF, OPEN)
    assert mine.result == "SATISFIED" and mine.excluded_untrusted_observation_ids == []


def test_valid_tag_for_a_different_contract_version_is_not_counted(env) -> None:
    repo, exe = env
    v1 = trusted_observation(repo, exe, _cond(), "authoritative_negative", EARLIER)
    assert _ev(repo, [v1], OPEN).result == "VIOLATION"  # control: version "1"
    r = _ev(repo, [v1], OPEN, contract_version="2")
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [v1.id]


# --- authorized producer -----------------------------------------------------


def test_valid_tag_from_unauthorized_producer_is_not_counted(env) -> None:
    repo, exe = env
    genuine = trusted_observation(repo, exe, _cond(), "positive", EARLIER)
    r = _ev(repo, [genuine], OPEN, trusted_producers=frozenset({"someone_else"}))
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [genuine.id]


def test_trusted_producers_is_an_explicit_extensible_parameter(env) -> None:
    repo, exe = env
    genuine = trusted_observation(repo, exe, _cond(), "positive", EARLIER)
    extended = DEFAULT_TRUSTED_PRODUCERS | {"local_artifact_checker"}
    assert _ev(repo, [genuine], OPEN, trusted_producers=extended).result == "SATISFIED"
    # Task 14.2: the enumerated default adds the local artifact checker.
    assert DEFAULT_TRUSTED_PRODUCERS == frozenset({"independent_checker", "local_artifact_checker"})


# --- fail closed -------------------------------------------------------------


@pytest.mark.parametrize("otype", ["positive", "authoritative_negative"])
def test_no_verifier_supplied_fails_closed(env, otype) -> None:
    repo, exe = env
    genuine = trusted_observation(repo, exe, _cond(), otype, EARLIER)
    r = evaluate_condition(
        _cond(), [genuine], NOW, CUTOFF, OPEN, contract_version=CONTRACT_VERSION
    )  # no verifier
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [genuine.id]


@pytest.mark.parametrize("otype", ["positive", "authoritative_negative"])
def test_no_contract_version_supplied_fails_closed(env, otype) -> None:
    repo, exe = env
    genuine = trusted_observation(repo, exe, _cond(), otype, EARLIER)
    r = evaluate_condition(
        _cond(), [genuine], NOW, CUTOFF, OPEN, verifier=repo.provenance_verifier()
    )  # no contract_version
    assert r.result == "PENDING" and r.excluded_untrusted_observation_ids == [genuine.id]
    expired = evaluate_condition(
        _cond(), [genuine], NOW, CUTOFF, EXPIRED, verifier=repo.provenance_verifier()
    )
    assert expired.result == "INCONCLUSIVE"


# --- mixed evidence ----------------------------------------------------------


def test_genuine_positive_with_forged_negative_is_satisfied_not_conflict(env) -> None:
    repo, exe = env
    p = trusted_observation(repo, exe, _cond(), "positive", EARLIER)
    n = untrusted_observation(repo, exe, _cond(), "authoritative_negative", EARLIER)
    for window in (OPEN, EXPIRED):
        r = _ev(repo, [p, n], window)
        assert r.result == "SATISFIED" and r.conflict_finding is None
        assert r.supporting_observation_ids == [p.id]
        assert r.excluded_untrusted_observation_ids == [n.id]


def test_genuine_negative_with_forged_positive_is_violation(env) -> None:
    repo, exe = env
    n = trusted_observation(repo, exe, _cond(), "authoritative_negative", EARLIER)
    p = untrusted_observation(repo, exe, _cond(), "positive", EARLIER)
    for window in (OPEN, EXPIRED):
        r = _ev(repo, [n, p], window)
        assert r.result == "VIOLATION" and r.conflict_finding is None
        assert r.supporting_observation_ids == [n.id]
        assert r.excluded_untrusted_observation_ids == [p.id]


# --- preservation and reporting ---------------------------------------------


def test_untrusted_evidence_is_preserved_and_reported(env) -> None:
    repo, exe = env
    forged = untrusted_observation(repo, exe, _cond(), "positive", EARLIER)
    before = repo.get_observation(forged.id)
    r = _ev(repo, [forged], OPEN)
    after = repo.get_observation(forged.id)
    assert after is not None and after == before  # not deleted, not mutated
    assert after.status == "active"
    assert r.excluded_untrusted_observation_ids == [forged.id]
    f = r.untrusted_evidence_finding
    assert f is not None and f.kind == "evidence_gap"
    assert f.observation_ids == []  # R5.2: evidence-gap findings reference zero observations
    assert f.condition_id == "cnd_target" and forged.id in f.note
    # Pure evaluation: nothing persisted by evaluate_condition.
    (count,) = repo.connection.execute("SELECT COUNT(*) FROM verification_finding").fetchone()
    assert count == 0


def test_no_untrusted_evidence_means_no_excluded_ids_or_finding(env) -> None:
    repo, exe = env
    r = _ev(repo, [trusted_observation(repo, exe, _cond(), "positive", EARLIER)], OPEN)
    assert r.excluded_untrusted_observation_ids == [] and r.untrusted_evidence_finding is None


# --- fail-safe-direction and non-terminal types need no provenance -----------


@pytest.mark.parametrize("window", [OPEN, EXPIRED])
def test_checker_error_without_provenance_is_still_inconclusive(env, window) -> None:
    repo, exe = env
    err = untrusted_observation(repo, exe, _cond(), "checker_error", EARLIER)
    assert err.provenance_mac is None
    r = _ev(repo, [err], window)
    assert r.result == "INCONCLUSIVE" and r.supporting_observation_ids == [err.id]
    assert r.excluded_untrusted_observation_ids == []  # not terminal evidence


def test_forged_checker_error_cannot_fabricate_a_violation_or_satisfaction(env) -> None:
    """A forged error can only withhold a verdict (INCONCLUSIVE), never create one."""
    repo, exe = env
    err = untrusted_observation(repo, exe, _cond(), "checker_error", EARLIER)
    p = trusted_observation(repo, exe, _cond(), "positive", EARLIER)
    assert _ev(repo, [err, p], OPEN).result == "INCONCLUSIVE"


def test_provisional_negative_needs_no_provenance_and_is_not_decisive(env) -> None:
    repo, exe = env
    prov = untrusted_observation(repo, exe, _cond(), "provisional_negative", EARLIER)
    assert _ev(repo, [prov], OPEN).result == "PENDING"
    assert _ev(repo, [prov], EXPIRED).result == "INCONCLUSIVE"


# --- genuine real-checker flows still behave as before -----------------------


def test_real_checker_flows_still_trusted_under_enforcement() -> None:
    """Real IndependentChecker output: provisional -> positive, and deadline negative."""
    clock = ManualClock()
    cond = _cond()
    with RunReportDB.create() as db, RunReportDB.create() as db2:
        repo = EvidenceRepository.open_memory(clock=clock)
        try:
            exe = seed_execution(repo, cond)
            start = clock.now()
            expiry = clock.window_expiry(start, 5000)

            def checker(d):
                return IndependentChecker(
                    db=d, repo=repo, clock=clock, condition=cond, contract_version="1"
                )

            def ev(obs):
                return evaluate_trusted(
                    repo, cond, obs, clock.now(), repo.committed_seq_cutoff(), expiry
                )

            prov = checker(db).check(execution_id=exe, window_start=start, window_ms=5000)
            assert prov.observation_type == "provisional_negative"
            assert ev([prov]).result == "PENDING"
            clock.advance(1000)
            with sqlite3.connect(db.path) as conn:
                conn.execute("INSERT INTO report (content, created_at) VALUES ('a', 't')")
            pos = checker(db).check(execution_id=exe, window_start=start, window_ms=5000)
            assert pos.observation_type == "positive"
            r = ev([prov, pos])
            assert r.result == "SATISFIED" and r.excluded_untrusted_observation_ids == []
            # A separate empty DB at the deadline yields a genuine authoritative negative.
            clock.advance(5000)
            neg = checker(db2).check(execution_id=exe, window_start=start, window_ms=5000)
            assert neg.observation_type == "authoritative_negative"
            assert ev([neg]).result == "VIOLATION"
            # Temporal transition (different snapshots): positive wins, no conflict.
            t = ev([neg, pos])
            assert t.result == "SATISFIED" and t.conflict_finding is None
        finally:
            repo.close()
