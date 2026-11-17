"""Task 6.4 — server-controlled identity contract for conflict evidence.

A matching ``source`` string, a payload label, a caller-supplied snapshot id, or
equal ``capture_ts`` must never decide trust or snapshot identity. Only a
provenance tag minted by the repository's trusted path and validated by the
repository verifier counts. This is the ``snapshot_identity_server_controlled``
contract: client identity strings can neither force nor suppress a conflict.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.faultlab import IndependentChecker, RunReportDB
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given, settings
from hypothesis import strategies as st

WINDOW_MS = 5000
COND_ID = "cnd_target"
T0 = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
CONTRACT_VERSION = "1"


def _cond() -> ContractCondition:
    return ContractCondition(
        id=COND_ID, observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )


def _seed(repo: EvidenceRepository) -> str:
    conn = repo.connection
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", T0.isoformat()),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (COND_ID, contract_id, "report_db.rows", '{"operator": "exists"}', WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "s", "buggy", 1),
    )
    conn.commit()
    return execution_id


def _obs(exe: str, otype: str = "positive", **kw) -> Observation:
    base = dict(
        execution_id=exe,
        condition_id=COND_ID,
        source=INDEPENDENT_CHECKER_SOURCE,
        observation_type=otype,
        capture_ts=T0,
        ingestion_seq=0,
        ingestion_ts=T0,
        classification="Recorded_Fact",
    )
    base.update(kw)
    return Observation(**base)


def _add_row(db: RunReportDB, content: str) -> None:
    with sqlite3.connect(db.path) as conn:
        conn.execute(
            "INSERT INTO report (content, created_at) VALUES (?, ?)", (content, f"t-{content}")
        )


@pytest.fixture
def env() -> Iterator[tuple[EvidenceRepository, str, TrustedProvenanceIdentity]]:
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=T0))
    exe = _seed(repo)
    yield repo, exe, TrustedProvenanceIdentity(repo.provenance_verifier())
    repo.close()


@pytest.fixture
def lab() -> Iterator[tuple[RunReportDB, ManualClock, EvidenceRepository, str, IndependentChecker]]:
    clock = ManualClock(start=T0)
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        exe = _seed(repo)
        yield db, clock, repo, exe, _checker(db, repo, clock)
        repo.close()


def _checker(db, repo, clock) -> IndependentChecker:
    return IndependentChecker(
        db=db, repo=repo, clock=clock, condition=_cond(), contract_version=CONTRACT_VERSION
    )


def _check(checker, exe, start, **kw) -> Observation:
    return checker.check(execution_id=exe, window_start=start, window_ms=WINDOW_MS, **kw)


def _trusted(
    repo, exe, otype="positive", snapshot="snap-A", sot="run-1", binding=None, **kw
) -> Observation:
    return repo.trusted_observation_writer().insert_checker_observation(
        _obs(exe, otype, **kw),
        source_of_truth_id=sot,
        snapshot_id=snapshot,
        condition_binding=binding or condition_binding_digest(_cond(), CONTRACT_VERSION),
    )


# -- impersonation ---------------------------------------------------------


def test_client_built_checker_label_cannot_impersonate_checker(env) -> None:
    repo, exe, ident = env
    p = _obs(exe, "positive")
    n = _obs(exe, "authoritative_negative")
    assert p.source == INDEPENDENT_CHECKER_SOURCE
    assert ident(p) is None and ident(n) is None
    assert not is_irreconcilable(p, n, _cond(), ident)
    assert (
        evaluate_condition(
            _cond(),
            [p, n],
            T0,
            1000,
            T0,
            identity=ident,
            verifier=repo.provenance_verifier(),
            contract_version=CONTRACT_VERSION,
        ).conflict_finding
        is None
    )


def test_generic_insert_discards_forged_provenance(env) -> None:
    repo, exe, ident = env
    genuine = _trusted(repo, exe, "positive")  # a real tag to copy from
    forged = _obs(
        exe,
        "positive",
        producer_id=INDEPENDENT_CHECKER_SOURCE,
        source_of_truth_id="run-1",
        snapshot_id="snap-A",
        condition_binding=genuine.condition_binding,
        provenance_mac=genuine.provenance_mac,
    )
    stored = repo.insert_observation(forged)
    assert (stored.producer_id, stored.source_of_truth_id) == (None, None)
    assert (stored.snapshot_id, stored.provenance_mac) == (None, None)
    assert stored.condition_binding is None  # the generic path cannot supply a binding
    row = repo.connection.execute(
        "SELECT producer_id, source_of_truth_id, snapshot_id, condition_binding, provenance_mac "
        "FROM observation WHERE id = ?",
        (stored.id,),
    ).fetchone()
    assert tuple(row) == (None, None, None, None, None)
    assert ident(repo.get_observation(stored.id)) is None
    # The same applies to the import path, which delegates to the generic insert.
    imported = repo.ingest_imported_observation(forged.model_copy(update={"id": new_id("obs_")}))
    assert imported.provenance_mac is None


# -- client labels cannot force or suppress a conflict ----------------------


def test_client_snapshot_label_cannot_manufacture_same_snapshot_conflict(env) -> None:
    repo, exe, ident = env
    p = _trusted(repo, exe, "positive", snapshot="snap-A", payload={"snapshot": "S"})
    n = _trusted(repo, exe, "authoritative_negative", snapshot="snap-B", payload={"snapshot": "S"})
    assert not is_irreconcilable(p, n, _cond(), ident)
    # Client rewrites snapshot_id to match, keeping the old MAC: tag is invalid.
    forged_n = n.model_copy(update={"snapshot_id": p.snapshot_id})
    assert ident(forged_n) is None
    assert not is_irreconcilable(p, forged_n, _cond(), ident)
    result = evaluate_condition(
        _cond(),
        [p, forged_n],
        T0,
        1000,
        T0,
        identity=ident,
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
    )
    assert result.conflict_finding is None and result.result == "SATISFIED"


def test_client_snapshot_label_cannot_suppress_genuine_conflict(env) -> None:
    repo, exe, ident = env
    p = _trusted(repo, exe, "positive", snapshot="snap-A", payload={"snapshot": "X"})
    n = _trusted(repo, exe, "authoritative_negative", snapshot="snap-A", payload={"snapshot": "Y"})
    assert is_irreconcilable(p, n, _cond(), ident)
    # A differently labelled / forged extra observation does not change the clash.
    noise = _obs(exe, "positive", snapshot_id="snap-Z", payload={"snapshot": "Z"})
    result = evaluate_condition(
        _cond(),
        [p, n, noise],
        T0,
        1000,
        T0,
        identity=ident,
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
    )
    assert result.result == "INCONCLUSIVE" and result.conflict_finding is not None
    assert set(result.conflict_finding.observation_ids) == {p.id, n.id}


def test_equal_capture_ts_alone_does_not_establish_same_snapshot(lab) -> None:
    db, clock, repo, exe, checker = lab
    start = clock.now()
    clock.advance(WINDOW_MS)
    n = _check(checker, exe, start)
    _add_row(db, "alpha")
    p = _check(checker, exe, start)  # same logical instant, different committed state
    assert p.capture_ts == n.capture_ts
    assert p.snapshot_id != n.snapshot_id
    assert not is_irreconcilable(
        p, n, _cond(), TrustedProvenanceIdentity(repo.provenance_verifier())
    )


def test_different_committed_states_of_same_db_are_distinct_snapshots(lab) -> None:
    db, clock, repo, exe, checker = lab
    start = clock.now()
    empty_1 = _check(checker, exe, start)
    clock.advance(10)  # different capture_ts, SAME committed state
    empty_2 = _check(checker, exe, start)
    _add_row(db, "alpha")
    one = _check(checker, exe, start)
    _add_row(db, "beta")
    two = _check(checker, exe, start)
    assert empty_1.snapshot_id == empty_2.snapshot_id  # identical state => identical id
    assert len({empty_1.snapshot_id, one.snapshot_id, two.snapshot_id}) == 3
    assert {o.source_of_truth_id for o in (empty_1, one, two)} == {db.report_db_identity}
    # Different run DB, same (empty) state => different snapshot identity.
    with RunReportDB.create() as other:
        other_checker = _checker(other, repo, clock)
        other_obs = _check(other_checker, exe, start)
    assert other_obs.snapshot_id != empty_1.snapshot_id


# -- invalid identity yields None ------------------------------------------


def test_missing_tampered_or_wrong_key_tags_yield_no_identity(env) -> None:
    repo, exe, ident = env
    good = _trusted(repo, exe, "positive")
    assert ident(good) is not None
    mac = good.provenance_mac
    flipped = ("0" if mac[0] != "0" else "1") + mac[1:]
    cases = [
        good.model_copy(update={"provenance_mac": flipped}),
        good.model_copy(update={"provenance_mac": "not-hex-é"}),
        good.model_copy(update={"provenance_mac": None}),
        good.model_copy(update={"snapshot_id": None}),
        good.model_copy(update={"condition_binding": None}),
        good.model_copy(update={"source_of_truth_id": None}),
        good.model_copy(update={"producer_id": None}),
        good.model_copy(update={"producer_id": "other_producer"}),
    ]
    for bad in cases:
        assert ident(bad) is None
    # A different store has a different server key: its verifier rejects this tag.
    other = EvidenceRepository.open_memory()
    try:
        assert TrustedProvenanceIdentity(other.provenance_verifier())(good) is None
    finally:
        other.close()
    # Invalid identity cannot manufacture authoritative conflict evidence.
    n = _trusted(repo, exe, "authoritative_negative")
    forged_n = n.model_copy(update={"provenance_mac": flipped})
    result = evaluate_condition(
        _cond(),
        [good, forged_n],
        T0,
        1000,
        T0,
        identity=ident,
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
    )
    assert result.conflict_finding is None


_COVERED = {
    "id": "obs_other",
    "execution_id": "exc_other",
    "condition_id": "cnd_other",
    "producer_id": "someone_else",
    "source_of_truth_id": "run-other",
    "snapshot_id": "snap-other",
    "condition_binding": "b" * 64,
    "observation_type": "authoritative_negative",
    "capture_ts": datetime(2030, 1, 1, tzinfo=UTC),
    "timestamp_trusted": False,
    "is_fixture": False,  # seeded execution is a fixture, so the stored value is True
}


@pytest.mark.parametrize("field", sorted(_COVERED))
def test_changing_any_mac_covered_field_invalidates_verification(env, field) -> None:
    repo, exe, _ident = env
    good = _trusted(repo, exe, "positive")
    verifier = repo.provenance_verifier()
    assert verifier.verify(good)
    assert not verifier.verify(good.model_copy(update={field: _COVERED[field]}))


def test_tampering_after_storage_invalidates_verification(env) -> None:
    repo, exe, ident = env
    for column, value in (
        ("observation_type", "authoritative_negative"),
        ("snapshot_id", "snap-tampered"),
        ("condition_binding", "c" * 64),
    ):
        good = _trusted(repo, exe, "positive")
        assert ident(repo.get_observation(good.id)) is not None
        repo.connection.execute(
            f"UPDATE observation SET {column} = ? WHERE id = ?", (value, good.id)
        )  # noqa: S608
        assert ident(repo.get_observation(good.id)) is None


def test_flipping_stored_is_fixture_column_invalidates_verification(env) -> None:
    repo, exe, ident = env
    good = _trusted(repo, exe, "positive")
    assert good.is_fixture is True and ident(repo.get_observation(good.id)) is not None
    repo.connection.execute("UPDATE observation SET is_fixture = 0 WHERE id = ?", (good.id,))
    assert ident(repo.get_observation(good.id)) is None


@pytest.mark.parametrize("written", [True, False])
def test_flipping_timestamp_trusted_invalidates_verification(env, written) -> None:
    repo, exe, ident = env
    good = _trusted(repo, exe, "positive", timestamp_trusted=written)
    assert good.timestamp_trusted is written
    assert repo.provenance_verifier().verify(good)
    assert ident(good) is not None
    assert ident(good.model_copy(update={"timestamp_trusted": not written})) is None
    # Post-storage tamper of the stored flag also fails closed.
    stored = repo.get_observation(good.id)
    assert ident(stored) is not None and stored.timestamp_trusted is written
    repo.connection.execute(
        "UPDATE observation SET timestamp_trusted = ? WHERE id = ?", (int(not written), good.id)
    )
    assert ident(repo.get_observation(good.id)) is None


def test_untrusted_timestamp_checker_observation_verifies_but_never_conflicts(env) -> None:
    repo, exe, ident = env
    p = _trusted(repo, exe, "positive", snapshot="snap-C", timestamp_trusted=False)
    n = _trusted(repo, exe, "authoritative_negative", snapshot="snap-C", timestamp_trusted=False)
    assert ident(repo.get_observation(p.id)) is not None
    assert ident(repo.get_observation(n.id)) is not None
    assert not is_irreconcilable(p, n, _cond(), ident)
    # Control: the same pair with trusted timestamps does conflict.
    p2 = _trusted(repo, exe, "positive", snapshot="snap-D")
    n2 = _trusted(repo, exe, "authoritative_negative", snapshot="snap-D")
    assert p2.timestamp_trusted and is_irreconcilable(p2, n2, _cond(), ident)


def test_trusted_observation_round_trips_and_verifies(env) -> None:
    repo, exe, ident = env
    good = _trusted(repo, exe, "positive")
    assert good.timestamp_trusted is True
    assert ident(repo.get_observation(good.id)) is not None


@settings(max_examples=40, deadline=None)
@given(
    field=st.sampled_from(
        [
            "producer_id",
            "source_of_truth_id",
            "snapshot_id",
            "condition_binding",
            "provenance_mac",
        ]
    ),
    value=st.text(min_size=1, max_size=20),
)
def test_property_any_replaced_tag_field_fails_verification(field, value) -> None:
    """Replacing any stored tag field with a different value never verifies."""
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=T0))
    try:
        exe = _seed(repo)
        good = _trusted(repo, exe, "positive")
        if getattr(good, field) == value:
            return
        assert not repo.provenance_verifier().verify(good.model_copy(update={field: value}))
    finally:
        repo.close()


def test_key_is_not_exposed_by_read_surfaces(env) -> None:
    repo, exe, _ident = env
    good = _trusted(repo, exe, "positive")
    (key,) = repo.connection.execute("SELECT key FROM provenance_key WHERE id = 1").fetchone()
    assert len(key) == 32
    assert key.hex() not in good.model_dump_json()
    assert key.hex() not in repr(repo.get_observation(good.id))
    assert not hasattr(repo.provenance_verifier(), "key")
    cols = [r[1] for r in repo.connection.execute("PRAGMA table_info(observation)")]
    assert "key" not in cols


def test_is_irreconcilable_snapshot_identity_server_controlled(env) -> None:
    """Task 6.4 completion check.

    Client-supplied identity strings can neither force nor suppress a
    same-snapshot conflict; only server-issued, verified identity drives it. The
    same principle backs the fix-evidence guard: a client label or SHA string
    never upgrades fix evidence (identical source digests stay ``unverified``
    whatever ref the client claims; see ``test_identical_source_digest_never_verified_git``).
    """
    from hauntgraph.engine.git_verify import verify_fix_evidence
    from hauntgraph.models.evidence import RunManifest

    repo, exe, ident = env
    # Force attempt: different server snapshots, identical client labels everywhere.
    p = _trusted(repo, exe, "positive", snapshot="snap-A", payload={"snapshot": "S"})
    n = _trusted(repo, exe, "authoritative_negative", snapshot="snap-B", payload={"snapshot": "S"})
    assert not is_irreconcilable(p, n, _cond(), ident)
    # Suppress attempt: same server snapshot, different client labels.
    p2 = _trusted(repo, exe, "positive", snapshot="snap-C", payload={"snapshot": "1"})
    n2 = _trusted(repo, exe, "authoritative_negative", snapshot="snap-C", payload={"snapshot": "2"})
    assert is_irreconcilable(p2, n2, _cond(), ident)

    def manifest(ref: str) -> RunManifest:
        return RunManifest(
            execution_id=new_id("exc_"),
            task_identity="t",
            contract_id="ctr_1",
            contract_version="1",
            logical_input_digest="lid",
            fault_config_digest="fcd",
            fault_seed=1,
            implementation_version_label="impl",
            source_digest="same-digest",
            change_reference=ref,
            report_db_identity="run-1",
            created_at=T0,
        )

    evidence = verify_fix_evidence(manifest("a" * 40), manifest("b" * 40), "c" * 40)
    assert evidence.status == "unverified" and evidence.fix_case == "reexecution_no_new_fix"


def test_schema_rejects_partial_provenance_tag(env) -> None:
    repo, exe, _ident = env
    good = _trusted(repo, exe, "positive")
    with pytest.raises(sqlite3.IntegrityError):
        repo.connection.execute(
            "UPDATE observation SET provenance_mac = NULL WHERE id = ?", (good.id,)
        )
