"""Cross-task integration: real IndependentChecker output -> verifier-backed identity.

Tasks 6.2 x 9.3 x 6.4. Genuine checker Observations are written through the
repository trusted path and resolved by ``TrustedProvenanceIdentity`` backed by
the repository verifier.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    default_identity,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.faultlab import INDEPENDENT_CHECKER_SOURCE as FAULTLAB_SOURCE
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

WINDOW_MS = 5000
COND_ID = "cnd_target"
CONTRACT_VERSION = "1"


def _cond() -> ContractCondition:
    return ContractCondition(
        id=COND_ID, observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )


def _equals_cond(expected: str) -> ContractCondition:
    """Same condition id as ``_cond()`` but a different predicate (a different proposition)."""
    return ContractCondition(
        id=COND_ID,
        observable_source="report_db.rows",
        predicate=Predicate(operator="equals", expected=expected),
    )


def _checker_for(db, repo, clock, cond: ContractCondition) -> IndependentChecker:
    return IndependentChecker(
        db=db, repo=repo, clock=clock, condition=cond, contract_version=CONTRACT_VERSION
    )


def _seed(repo: EvidenceRepository) -> str:
    conn = repo.connection
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", "2025-01-01T12:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (COND_ID, contract_id, "report_db.rows", '{"operator": "exists"}', WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


@pytest.fixture
def env() -> Iterator[tuple[RunReportDB, ManualClock, EvidenceRepository, str, IndependentChecker]]:
    clock = ManualClock()
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        exe = _seed(repo)
        yield db, clock, repo, exe, _checker_for(db, repo, clock, _cond())
        repo.close()


def _commit_row(db, repo, exe, clock) -> None:
    res = execute_persistence_attempt(
        db=db,
        repo=repo,
        execution_id=exe,
        attempt_number=1,
        policy=SeededFaultPolicy(enabled=False),
        clock=clock,
    )
    assert res.committed


def _drop_rows(db: RunReportDB) -> None:
    with sqlite3.connect(db.path) as conn:
        conn.execute("DELETE FROM report")


def _check(checker, exe, start) -> Observation:
    return checker.check(execution_id=exe, window_start=start, window_ms=WINDOW_MS)


def _identity(repo) -> TrustedProvenanceIdentity:
    return TrustedProvenanceIdentity(repo.provenance_verifier())


def _add_row(db: RunReportDB, content: str) -> None:
    with sqlite3.connect(db.path) as conn:
        conn.execute(
            "INSERT INTO report (content, created_at) VALUES (?, ?)",
            (content, f"t-{content}"),
        )


def _eval(repo, clock, observations, window, **kw):
    return evaluate_condition(
        _cond(),
        observations,
        clock.now(),
        repo.committed_seq_cutoff(),
        window,
        identity=_identity(repo),
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
        **kw,
    )


def test_checker_source_is_single_constant_and_tag_is_authority(env) -> None:
    db, clock, repo, exe, checker = env
    assert FAULTLAB_SOURCE is INDEPENDENT_CHECKER_SOURCE
    assert INDEPENDENT_CHECKER_SOURCE == "independent_checker"
    obs = _check(checker, exe, clock.now())
    assert obs.source == INDEPENDENT_CHECKER_SOURCE
    assert obs.producer_id == INDEPENDENT_CHECKER_SOURCE
    assert obs.source_of_truth_id == db.report_db_identity
    ident = _identity(repo)
    assert ident(repo.get_observation(obs.id)) is not None  # read-back keeps the tag
    # The source label is not authority: dropping the tag removes identity,
    # changing the label does not.
    assert ident(obs.model_copy(update={"provenance_mac": None})) is None
    assert ident(obs.model_copy(update={"source": "attacker-label"})) is not None
    assert default_identity(obs) is None  # no verifier => fail closed


def test_genuine_checker_observation_flows_through_evaluate_condition(env) -> None:
    db, clock, repo, exe, checker = env
    start = clock.now()
    _commit_row(db, repo, exe, clock)
    p = _check(checker, exe, start)
    expiry = clock.window_expiry(start, WINDOW_MS)
    result = _eval(repo, clock, [p], expiry)
    assert p.observation_type == "positive"
    assert result.result == "SATISFIED" and result.conflict_finding is None


def test_different_predicates_over_same_state_are_not_a_conflict(env) -> None:
    """Two predicates over ONE committed state are two propositions, not a contradiction.

    The report table holds a single row ``alpha``. A checker bound to
    ``equals alpha`` reads positive; a checker bound to ``equals beta`` reads
    authoritative_negative. Both see the same snapshot, but their
    condition_binding differs, so they answer different questions and must
    never be an irreconcilable conflict. Real checker output throughout.
    """
    db, clock, repo, exe, _checker = env
    start = clock.now()
    clock.advance(WINDOW_MS)  # at the deadline: absence is authoritative
    _add_row(db, "alpha")
    cond_a, cond_b = _equals_cond("alpha"), _equals_cond("beta")
    p = _check(_checker_for(db, repo, clock, cond_a), exe, start)
    n = _check(_checker_for(db, repo, clock, cond_b), exe, start)
    assert (p.observation_type, n.observation_type) == ("positive", "authoritative_negative")
    assert p.snapshot_id == n.snapshot_id  # same committed state
    assert p.condition_binding == condition_binding_digest(cond_a, CONTRACT_VERSION)
    assert n.condition_binding == condition_binding_digest(cond_b, CONTRACT_VERSION)
    assert p.condition_binding != n.condition_binding
    ident = _identity(repo)
    assert ident(p) is not None and ident(n) is not None
    assert not is_irreconcilable(p, n, cond_a, ident)
    assert not is_irreconcilable(n, p, cond_a, ident)
    result = _eval(repo, clock, [p, n], clock.window_expiry(start, WINDOW_MS))
    assert result.conflict_finding is None


def test_same_binding_same_snapshot_contradiction_via_trusted_writer_is_conflict(env) -> None:
    """CONTROLLED MODEL of corrupted evidence, not something a checker produces.

    Two TRUSTED observations (written through the trusted writer capability)
    share condition, binding AND snapshot_id but carry opposing types. A single
    honest checker over one committed state cannot produce this (the same
    predicate over the same rows has one answer), so it models an
    inconsistent-checker or corrupted-evidence scenario. It proves the resolver
    and Stage 1 flag such a pair as a conflict.
    """
    db, clock, repo, exe, _checker = env
    writer = repo.trusted_observation_writer()
    start = clock.now()
    binding = condition_binding_digest(_cond(), CONTRACT_VERSION)

    def _w(otype: str) -> Observation:
        return writer.insert_checker_observation(
            Observation(
                execution_id=exe,
                condition_id=COND_ID,
                source=INDEPENDENT_CHECKER_SOURCE,
                observation_type=otype,
                capture_ts=start,
                ingestion_seq=0,
                ingestion_ts=start,
                classification="Recorded_Fact",
            ),
            source_of_truth_id=db.report_db_identity,
            snapshot_id="snap-shared",
            condition_binding=binding,
        )

    p, n = _w("positive"), _w("authoritative_negative")
    assert is_irreconcilable(p, n, _cond(), _identity(repo))
    result = _eval(repo, clock, [p, n], clock.window_expiry(start, WINDOW_MS))
    assert result.result == "INCONCLUSIVE"
    assert result.conflict_finding is not None
    assert set(result.conflict_finding.observation_ids) == {p.id, n.id}


def test_same_snapshot_different_binding_via_trusted_writer_is_not_conflict(env) -> None:
    """Even on an identical snapshot_id, different bindings never conflict."""
    db, clock, repo, exe, _checker = env
    writer = repo.trusted_observation_writer()
    start = clock.now()

    def _w(otype: str, cond: ContractCondition) -> Observation:
        return writer.insert_checker_observation(
            Observation(
                execution_id=exe,
                condition_id=COND_ID,
                source=INDEPENDENT_CHECKER_SOURCE,
                observation_type=otype,
                capture_ts=start,
                ingestion_seq=0,
                ingestion_ts=start,
                classification="Recorded_Fact",
            ),
            source_of_truth_id=db.report_db_identity,
            snapshot_id="snap-shared",
            condition_binding=condition_binding_digest(cond, CONTRACT_VERSION),
        )

    p = _w("positive", _equals_cond("alpha"))
    n = _w("authoritative_negative", _equals_cond("beta"))
    assert not is_irreconcilable(p, n, _cond(), _identity(repo))


def test_negative_then_later_committed_positive_is_transition_not_conflict(env) -> None:
    db, clock, repo, exe, checker = env
    start = clock.now()
    clock.advance(WINDOW_MS)
    n = _check(checker, exe, start)  # authoritative absence at the deadline
    clock.advance(1000)
    _commit_row(db, repo, exe, clock)  # row lands later: a different committed state
    p = _check(checker, exe, start)
    assert (n.observation_type, p.observation_type) == ("authoritative_negative", "positive")
    assert p.snapshot_id != n.snapshot_id
    assert not is_irreconcilable(p, n, _cond(), _identity(repo))
    later_window = clock.window_expiry(clock.now(), WINDOW_MS)  # positive is inside the window
    result = _eval(repo, clock, [n, p], later_window)
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None


def test_asof_result_unchanged_by_later_ingestion_and_supersession(env) -> None:
    db, clock, repo, exe, checker = env
    start = clock.now()
    clock.advance(WINDOW_MS)
    n = _check(checker, exe, start)
    now1, cutoff1 = clock.now(), repo.committed_seq_cutoff()
    expiry1 = clock.window_expiry(start, WINDOW_MS)
    resolver = repository_status_as_of(repo)
    ident = _identity(repo)

    def at1(observations):
        return evaluate_condition(
            _cond(),
            observations,
            now1,
            cutoff1,
            expiry1,
            status_as_of=resolver,
            identity=ident,
            verifier=repo.provenance_verifier(),
            contract_version=CONTRACT_VERSION,
        )

    first = at1([n])
    assert first.result == "VIOLATION"

    clock.advance(1000)
    _commit_row(db, repo, exe, clock)
    p = _check(checker, exe, start)
    repo.supersede_observation(n.id, new_status="superseded")
    all_obs = [repo.get_observation(n.id), repo.get_observation(p.id)]
    assert at1(all_obs).result == first.result  # later ingestion + supersession ignored
    later = evaluate_condition(
        _cond(),
        all_obs,
        clock.now(),
        repo.committed_seq_cutoff(),
        clock.window_expiry(clock.now(), WINDOW_MS),
        status_as_of=resolver,
        identity=ident,
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
    )
    assert later.result == "SATISFIED"
