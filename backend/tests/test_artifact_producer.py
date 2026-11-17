"""Task 14.2: the enumerated trusted-producer allowlist and the artifact checker's identity."""

from __future__ import annotations

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import (
    DEFAULT_TRUSTED_PRODUCERS,
    INDEPENDENT_CHECKER_SOURCE,
    KNOWN_PRODUCERS,
    LOCAL_ARTIFACT_CHECKER_PRODUCER,
)
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.store.repository import EvidenceRepository

from tests.trusted_fixtures import (
    CONTRACT_VERSION,
    forged_tag_copy,
    seed_execution,
    trusted_observation,
    untrusted_observation,
)

START = ManualClock().now()


@pytest.fixture
def env():
    clock = ManualClock()
    repo = EvidenceRepository.open(":memory:", clock=clock)
    cond = ContractCondition(
        observable_source="artifact:/status", predicate=Predicate(operator="exists")
    )
    exe = seed_execution(repo, cond)
    yield repo, exe, cond, clock
    repo.close()


def _eval(repo, cond, observations, clock, **kw):
    clock.advance(60_000)
    return evaluate_condition(
        cond,
        observations,
        clock.now(),
        repo.committed_seq_cutoff(),
        START,
        verifier=repo.provenance_verifier(),
        contract_version=CONTRACT_VERSION,
        **kw,
    )


def test_producer_sets_are_enumerated():
    assert KNOWN_PRODUCERS == frozenset({INDEPENDENT_CHECKER_SOURCE, "local_artifact_checker"})
    assert DEFAULT_TRUSTED_PRODUCERS == KNOWN_PRODUCERS


@pytest.mark.parametrize("producer", ["", "someone_else", "LOCAL_ARTIFACT_CHECKER", "agent"])
def test_unknown_producer_cannot_get_a_trusted_writer(env, producer):
    repo, *_ = env
    with pytest.raises(ValueError, match="unknown trusted producer"):
        repo.trusted_observation_writer(producer)


def test_default_writer_is_still_the_independent_checker(env):
    repo, exe, cond, clock = env
    obs = trusted_observation(repo, exe, cond, "positive", START)
    assert obs.producer_id == obs.source == INDEPENDENT_CHECKER_SOURCE
    assert repo.provenance_verifier().verify(obs)


def test_artifact_producer_writer_stamps_its_own_producer(env):
    repo, exe, cond, clock = env
    from hauntgraph.engine.identity import condition_binding_digest

    from tests.trusted_fixtures import _base

    obs = repo.trusted_observation_writer(
        LOCAL_ARTIFACT_CHECKER_PRODUCER
    ).insert_checker_observation(
        _base(exe, cond, "positive", START, source="agent_claims_this"),
        source_of_truth_id="artifact:" + "a" * 64,
        snapshot_id="s",
        condition_binding=condition_binding_digest(cond, CONTRACT_VERSION),
    )
    assert obs.producer_id == obs.source == LOCAL_ARTIFACT_CHECKER_PRODUCER
    assert repo.provenance_verifier().verify(obs)
    assert _eval(repo, cond, [obs], clock).result == "SATISFIED"


def test_client_built_artifact_producer_observation_does_not_verify(env):
    repo, exe, cond, clock = env
    plain = untrusted_observation(repo, exe, cond, "positive", START)
    forged = forged_tag_copy(plain).model_copy(
        update={"producer_id": LOCAL_ARTIFACT_CHECKER_PRODUCER, "source": "local_artifact_checker"}
    )
    assert not repo.provenance_verifier().verify(forged)
    assert not repo.provenance_verifier().verify(plain)
    assert _eval(repo, cond, [forged], clock).result == "INCONCLUSIVE"


def test_stage1_ignores_artifact_evidence_with_mismatched_binding(env):
    repo, exe, cond, clock = env
    other = ContractCondition(
        id=cond.id,
        observable_source="artifact:/status",
        predicate=Predicate(operator="equals", expected="other"),
    )
    from hauntgraph.engine.identity import condition_binding_digest

    from tests.trusted_fixtures import _base

    wrong = repo.trusted_observation_writer(
        LOCAL_ARTIFACT_CHECKER_PRODUCER
    ).insert_checker_observation(
        _base(exe, cond, "authoritative_negative", START),
        source_of_truth_id="artifact:" + "b" * 64,
        snapshot_id="s",
        condition_binding=condition_binding_digest(other, CONTRACT_VERSION),
    )
    r = _eval(repo, cond, [wrong], clock)
    assert r.result == "INCONCLUSIVE" and r.excluded_untrusted_observation_ids == [wrong.id]


def test_artifact_producer_untrusted_when_not_in_the_configured_set(env):
    repo, exe, cond, clock = env
    from hauntgraph.engine.identity import condition_binding_digest

    from tests.trusted_fixtures import _base

    obs = repo.trusted_observation_writer(
        LOCAL_ARTIFACT_CHECKER_PRODUCER
    ).insert_checker_observation(
        _base(exe, cond, "positive", START),
        source_of_truth_id="artifact:" + "c" * 64,
        snapshot_id="s",
        condition_binding=condition_binding_digest(cond, CONTRACT_VERSION),
    )
    r = _eval(repo, cond, [obs], clock, trusted_producers=frozenset({INDEPENDENT_CHECKER_SOURCE}))
    assert r.result == "INCONCLUSIVE"


def test_sample_path_keeps_independent_checker_producer(tmp_path, capsys):
    import json

    from hauntgraph.cli.main import main

    assert (
        main(
            [
                "evaluate",
                "--sample",
                "phantom_success:corrected",
                "--format",
                "json",
                "--db",
                str(tmp_path / "s.db"),
            ]
        )
        == 0
    )
    doc = json.loads(capsys.readouterr().out)
    obs = doc["verified"]["observations"]
    assert {o["provenance"]["producer_id"] for o in obs} == {INDEPENDENT_CHECKER_SOURCE}
    assert all(o["provenance"]["verified"] and o["is_fixture"] for o in obs)
