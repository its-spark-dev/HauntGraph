"""Shared fixtures for trusted vs. untrusted terminal evidence (Preflight 1).

Single source of truth for building Observations that Stage 1 must trust (a
genuine server-issued provenance tag whose condition binding names the
condition being evaluated) and Observations it must NOT trust (generic insert
path, forged tag fields, wrong key, wrong binding, unauthorized producer).

Genuine trust comes only from ``repo.trusted_observation_writer()``; nothing
here weakens the production verifier. Later tasks (7.x) should reuse this
module rather than hand-building terminal observations.
"""

from __future__ import annotations

from datetime import datetime

from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    condition_binding_digest,
)
from hauntgraph.engine.stage1 import ConditionEvaluation, evaluate_condition
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository, ProvenanceVerifier

CONTRACT_VERSION = "1"
FIXTURE_SOURCE_OF_TRUTH = "sot-fixture"


def seed_execution(
    repo: EvidenceRepository,
    condition: ContractCondition,
    *,
    contract_version: str = CONTRACT_VERSION,
    window_ms: int = 5000,
) -> str:
    """Insert a contract/condition/execution parent chain; return the execution id."""
    conn = repo.connection
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", contract_version, "2025-01-01T12:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (
            condition.id,
            contract_id,
            condition.observable_source,
            condition.predicate.model_dump_json(),
            window_ms,
            1,
        ),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, contract_version, "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


def _base(
    execution_id: str,
    condition: ContractCondition,
    observation_type: str,
    capture_ts: datetime,
    **overrides,
) -> Observation:
    fields = dict(
        execution_id=execution_id,
        condition_id=condition.id,
        source=INDEPENDENT_CHECKER_SOURCE,
        observation_type=observation_type,
        capture_ts=capture_ts,
        ingestion_seq=0,
        ingestion_ts=capture_ts,
        classification="Recorded_Fact",
    )
    fields.update(overrides)
    return Observation(**fields)


def trusted_observation(
    repo: EvidenceRepository,
    execution_id: str,
    condition: ContractCondition,
    observation_type: str,
    capture_ts: datetime,
    *,
    contract_version: str = CONTRACT_VERSION,
    snapshot_id: str = "snap-1",
    source_of_truth_id: str = FIXTURE_SOURCE_OF_TRUTH,
    binding: str | None = None,
    **overrides,
) -> Observation:
    """Genuinely trusted observation via the repository's trusted writer.

    ``binding`` defaults to the digest of ``(condition, contract_version)``;
    pass another value (or another condition/version digest) to build a
    validly-TAGGED but wrongly-BOUND observation.
    """
    return repo.trusted_observation_writer().insert_checker_observation(
        _base(execution_id, condition, observation_type, capture_ts, **overrides),
        source_of_truth_id=source_of_truth_id,
        snapshot_id=snapshot_id,
        condition_binding=binding or condition_binding_digest(condition, contract_version),
    )


def untrusted_observation(
    repo: EvidenceRepository,
    execution_id: str,
    condition: ContractCondition,
    observation_type: str,
    capture_ts: datetime,
    *,
    source: str = INDEPENDENT_CHECKER_SOURCE,
    **overrides,
) -> Observation:
    """Client-style observation via the GENERIC insert path (no trusted tag).

    ``source`` defaults to the checker label on purpose: a label is not
    authority. Client-supplied tag fields in ``overrides`` are discarded by the
    repository at insert.
    """
    return repo.insert_observation(
        _base(execution_id, condition, observation_type, capture_ts, source=source, **overrides)
    )


def forged_tag_copy(genuine_or_plain: Observation, *, mac: str = "0" * 64) -> Observation:
    """In-memory copy carrying fully populated but INVALID provenance fields."""
    return genuine_or_plain.model_copy(
        update={
            "producer_id": INDEPENDENT_CHECKER_SOURCE,
            "source_of_truth_id": FIXTURE_SOURCE_OF_TRUTH,
            "snapshot_id": "forged-snap",
            "condition_binding": genuine_or_plain.condition_binding or "f" * 64,
            "provenance_mac": mac,
        }
    )


def wrong_key_verifier() -> ProvenanceVerifier:
    """A verifier holding a different key: no genuine tag verifies under it."""
    return ProvenanceVerifier(b"not-the-server-key-" * 2)


def evaluate_trusted(
    repo: EvidenceRepository,
    condition: ContractCondition,
    observations: list[Observation],
    now: datetime,
    seq_cutoff: int,
    window_expiry: datetime,
    *,
    contract_version: str | None = CONTRACT_VERSION,
    **kw,
) -> ConditionEvaluation:
    """``evaluate_condition`` wired with the repo's real verifier and identity."""
    kw.setdefault("verifier", repo.provenance_verifier())
    kw.setdefault("identity", TrustedProvenanceIdentity(repo.provenance_verifier()))
    return evaluate_condition(
        condition,
        observations,
        now,
        seq_cutoff,
        window_expiry,
        contract_version=contract_version,
        **kw,
    )
