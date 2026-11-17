"""Task 6.2 — is_irreconcilable(): same-snapshot conflict vs temporal transition."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    IdentityKey,
    TrustedProvenanceIdentity,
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


def _cond() -> ContractCondition:
    return ContractCondition(
        id="cnd_target", observable_source="report_db.rows", predicate=Predicate(operator="exists")
    )


def _obs(**overrides) -> Observation:
    base = dict(
        execution_id="exc_1",
        condition_id="cnd_target",
        source=INDEPENDENT_CHECKER_SOURCE,
        observation_type="positive",
        capture_ts=T1,
        ingestion_seq=1,
        ingestion_ts=T1,
        classification="Recorded_Fact",
    )
    base.update(overrides)
    return Observation(**base)


def _eval(observations, window=OPEN, **kw):
    return evaluate_condition(_cond(), observations, NOW, CUTOFF, window, **kw)


def test_same_snapshot_positive_and_authoritative_negative_is_conflict() -> None:
    p = _obs(observation_type="positive")
    n = _obs(observation_type="authoritative_negative", ingestion_seq=2)
    for window in (OPEN, EXPIRED):
        result = _eval([p, n], window)
        assert result.result == "INCONCLUSIVE"
        finding = result.conflict_finding
        assert finding is not None and finding.kind == "conflict"
        assert set(finding.observation_ids) == {p.id, n.id}
        assert finding.condition_id == "cnd_target"


def test_different_logical_time_transition_is_satisfied_not_conflict() -> None:
    n = _obs(observation_type="authoritative_negative", capture_ts=T1)
    p = _obs(observation_type="positive", capture_ts=T2, ingestion_seq=2)
    result = _eval([n, p])
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None
    assert not is_irreconcilable(p, n, _cond())


def test_provisional_negative_then_positive_is_satisfied() -> None:
    prov = _obs(observation_type="provisional_negative", capture_ts=T1)
    p = _obs(observation_type="positive", capture_ts=T2, ingestion_seq=2)
    result = _eval([prov, p])
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None


def test_equal_timestamp_but_different_snapshot_is_not_conflict() -> None:
    """Equal capture_ts is not sufficient: a server-stamped snapshot token differs."""
    p = _obs(observation_type="positive")
    n = _obs(observation_type="authoritative_negative", ingestion_seq=2)
    tokens = {p.id: "snap-A", n.id: "snap-B"}
    identity = TrustedProvenanceIdentity(snapshot_token=lambda o: tokens.get(o.id))
    result = _eval([p, n], identity=identity)
    assert result.result == "SATISFIED"
    assert result.conflict_finding is None


def test_equal_timestamp_different_source_of_truth_is_not_conflict() -> None:
    identity = TrustedProvenanceIdentity(trusted_sources={INDEPENDENT_CHECKER_SOURCE, "replica"})
    p = _obs(observation_type="positive")
    n = _obs(observation_type="authoritative_negative", source="replica", ingestion_seq=2)
    assert p.capture_ts == n.capture_ts
    assert not is_irreconcilable(p, n, _cond(), identity)


def test_server_token_can_make_different_timestamps_same_snapshot() -> None:
    """The seam is strengthenable: a shared server token wins over timestamps."""
    p = _obs(observation_type="positive", capture_ts=T2)
    n = _obs(observation_type="authoritative_negative", capture_ts=T1, ingestion_seq=2)
    identity = TrustedProvenanceIdentity(snapshot_token=lambda o: "snap-X")
    assert is_irreconcilable(p, n, _cond(), identity)


def test_untrusted_timestamp_observation_cannot_create_or_suppress_conflict() -> None:
    p = _obs(observation_type="positive")
    bad_n = _obs(observation_type="authoritative_negative", timestamp_trusted=False)
    # Cannot create a conflict: excluded by admissibility, positive stands alone.
    assert _eval([p, bad_n]).result == "SATISFIED"
    assert not is_irreconcilable(p, bad_n, _cond())
    # Cannot suppress one: an untrusted extra observation does not hide a real clash.
    n = _obs(observation_type="authoritative_negative", ingestion_seq=2)
    bad_p = _obs(observation_type="positive", timestamp_trusted=False, ingestion_seq=3)
    assert _eval([p, n, bad_p]).result == "INCONCLUSIVE"


def test_client_free_text_labels_cannot_manufacture_or_suppress_conflict() -> None:
    # Manufacture: different snapshots, but payloads claim identical snapshot labels.
    p = _obs(observation_type="positive", capture_ts=T2, payload={"snapshot": "S", "source": "db"})
    n = _obs(
        observation_type="authoritative_negative",
        capture_ts=T1,
        ingestion_seq=2,
        payload={"snapshot": "S", "source": "db"},
    )
    assert _eval([p, n]).result == "SATISFIED"
    # Suppress: same snapshot, but payloads claim different snapshot labels.
    p2 = _obs(observation_type="positive", payload={"snapshot": "A"})
    n2 = _obs(observation_type="authoritative_negative", ingestion_seq=2, payload={"snapshot": "B"})
    assert _eval([p2, n2]).result == "INCONCLUSIVE"
    # An untrusted free-text source label yields no identity: no conflict manufactured.
    n3 = _obs(observation_type="authoritative_negative", source="attacker-label", ingestion_seq=3)
    assert TrustedProvenanceIdentity()(n3) is None
    assert not is_irreconcilable(p2, n3, _cond())


def test_identity_key_is_independent_of_payload() -> None:
    a = _obs(payload={"snapshot": "1"})
    b = _obs(payload={"snapshot": "2"})
    ident = TrustedProvenanceIdentity()
    assert ident(a) == ident(b)
    assert isinstance(ident(a), IdentityKey)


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


def test_superseding_later_does_not_change_earlier_asof_conflict_decision() -> None:
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
    exec_id = _seed(repo.connection)

    def _store(otype: str) -> Observation:
        return repo.insert_observation(
            _obs(execution_id=exec_id, observation_type=otype, ingestion_seq=0)
        )

    p = _store("positive")
    n = _store("authoritative_negative")
    c1 = repo.committed_seq_cutoff()
    resolver = repository_status_as_of(repo)

    c2 = repo.supersede_observation(n.id, new_status="superseded")
    assert c2 > c1
    obs = [repo.get_observation(p.id), repo.get_observation(n.id)]

    before = evaluate_condition(_cond(), obs, NOW, c1, OPEN, status_as_of=resolver)
    assert before.result == "INCONCLUSIVE" and before.conflict_finding is not None
    after = evaluate_condition(_cond(), obs, NOW, c2, OPEN, status_as_of=resolver)
    assert after.result == "SATISFIED" and after.conflict_finding is None
    # Re-evaluating as-of the earlier cutoff is unchanged by the later supersession.
    again = evaluate_condition(_cond(), obs, NOW, c1, OPEN, status_as_of=resolver)
    assert again.result == before.result
    repo.close()
