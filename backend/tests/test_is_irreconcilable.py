"""Task 6.2 / 6.4 — is_irreconcilable(): same-snapshot conflict vs temporal transition.

Trusted observations are written through the repository's trusted writer (the
only path that can mint a provenance tag); identity is resolved by the
verifier-backed ``TrustedProvenanceIdentity``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    IdentityKey,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    default_identity,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
T1 = NOW - timedelta(seconds=10)
T2 = NOW - timedelta(seconds=5)
CUTOFF = 1000
OPEN = NOW + timedelta(seconds=5)
EXPIRED = NOW - timedelta(seconds=1)
SOT = "run-db-1"
BINDING = condition_binding_digest(
    ContractCondition(
        id="cnd_target", observable_source="report_db.rows", predicate=Predicate(operator="exists")
    ),
    "1",
)


def _cond() -> ContractCondition:
    return ContractCondition(
        id="cnd_target", observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )


class _Env:
    """A seeded repository plus helpers to store trusted / untrusted observations."""

    def __init__(self) -> None:
        self.repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
        self.exec_id = _seed(self.repo.connection)
        self.identity = TrustedProvenanceIdentity(self.repo.provenance_verifier())
        self.writer = self.repo.trusted_observation_writer()

    def trusted(
        self, otype="positive", *, snapshot="snap-A", sot=SOT, binding=BINDING, **kw
    ) -> Observation:
        return self.writer.insert_checker_observation(
            self.plain(otype, **kw),
            source_of_truth_id=sot,
            snapshot_id=snapshot,
            condition_binding=binding,
        )

    def plain(self, otype="positive", **kw) -> Observation:
        base = dict(
            execution_id=self.exec_id,
            condition_id="cnd_target",
            source=INDEPENDENT_CHECKER_SOURCE,
            observation_type=otype,
            capture_ts=T1,
            ingestion_seq=0,
            ingestion_ts=T1,
            classification="Recorded_Fact",
        )
        base.update(kw)
        return Observation(**base)

    def eval(self, observations, window=OPEN):
        return evaluate_condition(
            _cond(),
            observations,
            NOW,
            CUTOFF,
            window,
            identity=self.identity,
            verifier=self.repo.provenance_verifier(),
            contract_version="1",
        )


@pytest.fixture
def env():
    e = _Env()
    yield e
    e.repo.close()


def test_default_identity_is_fail_closed(env) -> None:
    p, n = env.trusted("positive"), env.trusted("authoritative_negative")
    assert default_identity(p) is None
    assert not is_irreconcilable(p, n, _cond())  # no resolver => no conflict
    assert is_irreconcilable(p, n, _cond(), env.identity)


def test_same_snapshot_positive_and_authoritative_negative_is_conflict(env) -> None:
    p = env.trusted("positive")
    n = env.trusted("authoritative_negative")
    for window in (OPEN, EXPIRED):
        result = env.eval([p, n], window)
        assert result.result == "INCONCLUSIVE"
        finding = result.conflict_finding
        assert finding is not None and finding.kind == "conflict"
        assert set(finding.observation_ids) == {p.id, n.id}
        assert finding.condition_id == "cnd_target"


def test_different_snapshot_transition_is_satisfied_not_conflict(env) -> None:
    n = env.trusted("authoritative_negative", snapshot="snap-A", capture_ts=T1)
    p = env.trusted("positive", snapshot="snap-B", capture_ts=T2)
    result = env.eval([n, p])
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None
    assert not is_irreconcilable(p, n, _cond(), env.identity)


def test_provisional_negative_then_positive_is_satisfied(env) -> None:
    prov = env.trusted("provisional_negative", snapshot="snap-A", capture_ts=T1)
    p = env.trusted("positive", snapshot="snap-B", capture_ts=T2)
    result = env.eval([prov, p])
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None


def test_equal_timestamp_but_different_snapshot_is_not_conflict(env) -> None:
    """Equal capture_ts is not sufficient: the server snapshot ids differ."""
    p = env.trusted("positive", snapshot="snap-A")
    n = env.trusted("authoritative_negative", snapshot="snap-B")
    assert p.capture_ts == n.capture_ts
    result = env.eval([p, n])
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None


def test_equal_timestamp_different_source_of_truth_is_not_conflict(env) -> None:
    p = env.trusted("positive", sot="run-db-1")
    n = env.trusted("authoritative_negative", sot="run-db-2")
    assert p.capture_ts == n.capture_ts and p.snapshot_id == n.snapshot_id
    assert not is_irreconcilable(p, n, _cond(), env.identity)


def test_server_snapshot_id_can_make_different_timestamps_same_snapshot(env) -> None:
    """The server snapshot id, not capture_ts, decides sameness."""
    p = env.trusted("positive", capture_ts=T2)
    n = env.trusted("authoritative_negative", capture_ts=T1)
    assert is_irreconcilable(p, n, _cond(), env.identity)


def test_untrusted_timestamp_observation_cannot_create_or_suppress_conflict(env) -> None:
    p = env.trusted("positive")
    bad_n = env.trusted("authoritative_negative", timestamp_trusted=False)
    assert env.eval([p, bad_n]).result == "SATISFIED"
    assert not is_irreconcilable(p, bad_n, _cond(), env.identity)
    n = env.trusted("authoritative_negative")
    bad_p = env.trusted("positive", timestamp_trusted=False)
    assert env.eval([p, n, bad_p]).result == "INCONCLUSIVE"


def test_client_free_text_labels_cannot_manufacture_or_suppress_conflict(env) -> None:
    # Manufacture: different server snapshots, payloads claim an identical snapshot label.
    p = env.trusted("positive", snapshot="snap-A", payload={"snapshot": "S", "source": "db"})
    n = env.trusted(
        "authoritative_negative", snapshot="snap-B", payload={"snapshot": "S", "source": "db"}
    )
    assert env.eval([p, n]).result == "SATISFIED"
    # Suppress: same server snapshot, payloads claim different snapshot labels.
    p2 = env.trusted("positive", payload={"snapshot": "A"})
    n2 = env.trusted("authoritative_negative", payload={"snapshot": "B"})
    assert env.eval([p2, n2]).result == "INCONCLUSIVE"
    # A client-built observation (checker label, no tag) has no identity.
    n3 = env.plain("authoritative_negative")
    assert env.identity(n3) is None
    assert not is_irreconcilable(p2, n3, _cond(), env.identity)


def test_identity_key_is_independent_of_payload(env) -> None:
    a = env.trusted(payload={"snapshot": "1"})
    b = env.trusted(payload={"snapshot": "2"})
    assert env.identity(a) == env.identity(b)
    assert isinstance(env.identity(a), IdentityKey)


def _seed(conn) -> str:
    contract_id = new_contract_id()
    execution_id = new_id("exc_")
    ts = NOW.isoformat()
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", ts),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        ("cnd_target", contract_id, "report_db.rows", '{"operator": "exists"}', 5000, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "s", "buggy", 1),
    )
    conn.commit()
    return execution_id


def test_superseding_later_does_not_change_earlier_asof_conflict_decision(env) -> None:
    repo = env.repo
    p = env.trusted("positive")
    n = env.trusted("authoritative_negative")
    c1 = repo.committed_seq_cutoff()
    resolver = repository_status_as_of(repo)

    c2 = repo.supersede_observation(n.id, new_status="superseded")
    assert c2 > c1
    obs = [repo.get_observation(p.id), repo.get_observation(n.id)]
    assert all(env.identity(o) is not None for o in obs)  # read-back keeps the tag

    def run(cutoff):
        return evaluate_condition(
            _cond(),
            obs,
            NOW,
            cutoff,
            OPEN,
            status_as_of=resolver,
            identity=env.identity,
            verifier=repo.provenance_verifier(),
            contract_version="1",
        )

    before = run(c1)
    assert before.result == "INCONCLUSIVE" and before.conflict_finding is not None
    after = run(c2)
    assert after.result == "SATISFIED" and after.conflict_finding is None
    assert run(c1).result == before.result
