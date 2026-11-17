"""Tests for the Task 2.2 evidence/verdict model layer.

These exercise the Pydantic v2 closed enums, required-field validation, the
three distinct time concepts, and the type-prefixed ULID identity for every
distinct evidence and verdict record. This is the model layer only — storage,
ingestion-marker assignment, and verdict logic are later tasks.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hauntgraph.models import (
    CLAIM_ALIGNMENT_ID_PREFIX,
    EXECUTION_CLAIM_ID_PREFIX,
    FIX_ID_PREFIX,
    OBSERVATION_ID_PREFIX,
    OUTCOME_VERDICT_ID_PREFIX,
    RETEST_ID_PREFIX,
    RUN_MANIFEST_ID_PREFIX,
    TOOL_INVOCATION_ID_PREFIX,
    VERIFICATION_FINDING_ID_PREFIX,
    ClaimAlignmentRecord,
    ExecutionClaim,
    Fix,
    ImplementationVersion,
    Observation,
    OutcomeVerdictRecord,
    Retest,
    RunManifest,
    ToolInvocation,
    VerificationFinding,
)
from pydantic import ValidationError

TS = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


def _observation(**overrides: object) -> Observation:
    """Build a valid Observation; override individual fields in tests."""
    fields: dict = {
        "execution_id": "exe_1",
        "condition_id": "cnd_1",
        "source": "independent",
        "observation_type": "positive",
        "capture_ts": TS,
        "ingestion_seq": 1,
        "ingestion_ts": TS,
        "classification": "Recorded_Fact",
    }
    fields.update(overrides)
    return Observation(**fields)


def test_evidence_models_fields_present() -> None:
    """Completion check: Observation requires its core evidence fields.

    Every Observation requires a non-empty ``source``, a ``capture_ts``, an
    ``ingestion_seq``, an ``ingestion_ts``, exactly one ``observation_type``,
    and exactly one ``classification``.
    """
    obs = _observation()
    assert obs.source == "independent"
    assert obs.capture_ts == TS
    assert obs.ingestion_seq == 1
    assert obs.ingestion_ts == TS
    assert obs.observation_type == "positive"
    assert obs.classification == "Recorded_Fact"

    # non-empty source is required
    with pytest.raises(ValidationError):
        _observation(source="")
    # capture_ts is required
    with pytest.raises(ValidationError):
        Observation(
            execution_id="exe_1",
            source="independent",
            observation_type="positive",
            ingestion_seq=1,
            ingestion_ts=TS,
            classification="Recorded_Fact",
        )
    # ingestion_seq is required
    with pytest.raises(ValidationError):
        Observation(
            execution_id="exe_1",
            source="independent",
            observation_type="positive",
            capture_ts=TS,
            ingestion_ts=TS,
            classification="Recorded_Fact",
        )
    # ingestion_ts is required
    with pytest.raises(ValidationError):
        Observation(
            execution_id="exe_1",
            source="independent",
            observation_type="positive",
            capture_ts=TS,
            ingestion_seq=1,
            classification="Recorded_Fact",
        )
    # observation_type is required (exactly one)
    with pytest.raises(ValidationError):
        Observation(
            execution_id="exe_1",
            source="independent",
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
            classification="Recorded_Fact",
        )
    # classification is required (exactly one)
    with pytest.raises(ValidationError):
        Observation(
            execution_id="exe_1",
            source="independent",
            observation_type="positive",
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
        )


def test_observation_type_closed_enum_rejects_bad_value() -> None:
    """A value outside the four-value observation_type enum is rejected."""
    for ok in ("positive", "provisional_negative", "authoritative_negative", "checker_error"):
        assert _observation(observation_type=ok).observation_type == ok
    with pytest.raises(ValidationError):
        _observation(observation_type="negative")
    with pytest.raises(ValidationError):
        _observation(observation_type="POSITIVE")


def test_timestamp_trusted_default_and_explicit_false() -> None:
    """``timestamp_trusted`` defaults to True and accepts an explicit False."""
    assert _observation().timestamp_trusted is True
    assert _observation(timestamp_trusted=False).timestamp_trusted is False


def test_observation_status_default_and_closed_enum() -> None:
    """``status`` defaults to active and rejects out-of-enum values."""
    assert _observation().status == "active"
    assert _observation(status="superseded").status == "superseded"
    assert _observation(status="absent").status == "absent"
    with pytest.raises(ValidationError):
        _observation(status="deleted")


def test_observation_classification_closed_enum() -> None:
    """``classification`` is closed to the four EvidenceClassification values."""
    for ok in ("Recorded_Fact", "Deterministic_Finding", "Hypothesis", "Unknown"):
        assert _observation(classification=ok).classification == ok
    with pytest.raises(ValidationError):
        _observation(classification="Fact")


def test_claim_and_observation_are_distinct_types() -> None:
    """A claim is never an Observation and vice-versa (no shared base cast)."""
    claim = ExecutionClaim(
        execution_id="exe_1",
        reported_status="success",
        capture_ts=TS,
        ingestion_seq=1,
        ingestion_ts=TS,
    )
    obs = _observation()
    assert not isinstance(claim, Observation)
    assert not isinstance(obs, ExecutionClaim)
    # A claim has no observation_type / source; an Observation has no reported_status.
    assert not hasattr(claim, "observation_type")
    assert not hasattr(obs, "reported_status")


def test_execution_claim_reported_status_closed_enum() -> None:
    """``reported_status`` includes unknown/non_terminal and rejects others."""
    for ok in ("success", "failure", "unknown", "non_terminal"):
        claim = ExecutionClaim(
            execution_id="exe_1",
            reported_status=ok,
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
        )
        assert claim.reported_status == ok
    with pytest.raises(ValidationError):
        ExecutionClaim(
            execution_id="exe_1",
            reported_status="pending",
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
        )


def test_tool_invocation_outcome_closed_enum_and_required_fields() -> None:
    """ToolInvocation requires its fields and closes ``outcome``."""
    tli = ToolInvocation(
        execution_id="exe_1",
        tool_name="persist_report",
        attempt_number=1,
        outcome="committed",
        capture_ts=TS,
        ingestion_seq=1,
        ingestion_ts=TS,
    )
    assert tli.outcome == "committed"
    for ok in ("committed", "failed", "rolled_back"):
        assert (
            ToolInvocation(
                execution_id="exe_1",
                tool_name="t",
                attempt_number=1,
                outcome=ok,
                capture_ts=TS,
                ingestion_seq=1,
                ingestion_ts=TS,
            ).outcome
            == ok
        )
    with pytest.raises(ValidationError):
        ToolInvocation(
            execution_id="exe_1",
            tool_name="t",
            attempt_number=1,
            outcome="aborted",
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
        )
    # attempt_number is 1-based
    with pytest.raises(ValidationError):
        ToolInvocation(
            execution_id="exe_1",
            tool_name="t",
            attempt_number=0,
            outcome="committed",
            capture_ts=TS,
            ingestion_seq=1,
            ingestion_ts=TS,
        )


def test_verification_finding_nullable_condition_and_empty_observations() -> None:
    """A finding may carry condition_id=None and zero observation_ids."""
    gap = VerificationFinding(
        execution_id="exe_1",
        condition_id=None,
        observation_ids=[],
        kind="evidence_gap",
        classification="Unknown",
        note="no evidence captured for the condition",
    )
    assert gap.condition_id is None
    assert gap.observation_ids == []

    # execution-scoped conflicting_claims finding also allows None condition_id
    conflict = VerificationFinding(
        execution_id="exe_1",
        kind="conflicting_claims",
        classification="Deterministic_Finding",
        note="claims conflict",
    )
    assert conflict.condition_id is None
    assert conflict.observation_ids == []


def test_verification_finding_kind_closed_enum() -> None:
    """``kind`` rejects values outside the six-value FindingKind enum."""
    for ok in (
        "support",
        "evidence_gap",
        "checker_error",
        "conflict",
        "untrusted_timestamp",
        "conflicting_claims",
    ):
        assert (
            VerificationFinding(
                execution_id="exe_1",
                kind=ok,
                classification="Deterministic_Finding",
                note="",
            ).kind
            == ok
        )
    with pytest.raises(ValidationError):
        VerificationFinding(
            execution_id="exe_1",
            kind="warning",
            classification="Deterministic_Finding",
            note="",
        )


def test_outcome_verdict_record_closed_enum_and_fields() -> None:
    """OutcomeVerdictRecord closes ``verdict`` and requires its time fields."""
    vdt = OutcomeVerdictRecord(
        execution_id="exe_1",
        verdict="VIOLATION",
        per_condition={"cnd_1": "VIOLATION"},
        evaluation_time=TS,
        seq_cutoff=5,
        recorded_at=TS,
    )
    assert vdt.verdict == "VIOLATION"
    assert vdt.seq_cutoff == 5
    for ok in ("VERIFIED", "VIOLATION", "PENDING", "INCONCLUSIVE"):
        assert (
            OutcomeVerdictRecord(
                execution_id="exe_1",
                verdict=ok,
                evaluation_time=TS,
                seq_cutoff=0,
                recorded_at=TS,
            ).verdict
            == ok
        )
    with pytest.raises(ValidationError):
        OutcomeVerdictRecord(
            execution_id="exe_1",
            verdict="PASS",
            evaluation_time=TS,
            seq_cutoff=0,
            recorded_at=TS,
        )
    # per_condition values are a closed enum too
    with pytest.raises(ValidationError):
        OutcomeVerdictRecord(
            execution_id="exe_1",
            verdict="VERIFIED",
            per_condition={"cnd_1": "OK"},
            evaluation_time=TS,
            seq_cutoff=0,
            recorded_at=TS,
        )


def test_claim_alignment_record_closed_enum() -> None:
    """ClaimAlignmentRecord closes ``alignment`` to the four values."""
    for ok in ("MATCH", "OVERCLAIM", "UNDERCLAIM", "NOT_ASSESSABLE"):
        assert (
            ClaimAlignmentRecord(
                execution_id="exe_1",
                alignment=ok,
                recorded_at=TS,
            ).alignment
            == ok
        )
    with pytest.raises(ValidationError):
        ClaimAlignmentRecord(execution_id="exe_1", alignment="ALIGNED", recorded_at=TS)


def test_fix_change_reference_and_evidence_status_enums() -> None:
    """Fix closes ``change_reference_kind`` and ``fix_evidence_status``."""
    fix = Fix(
        execution_before_id="exe_1",
        change_reference="abc123",
        change_reference_kind="git_sha",
    )
    # defaults to unverified — a client label alone is not proof
    assert fix.fix_evidence_status == "unverified"
    assert (
        Fix(
            execution_before_id="exe_1",
            change_reference="h",
            change_reference_kind="diff_hash",
            fix_evidence_status="verified_git",
        ).fix_evidence_status
        == "verified_git"
    )
    with pytest.raises(ValidationError):
        Fix(
            execution_before_id="exe_1",
            change_reference="x",
            change_reference_kind="svn_rev",
        )
    with pytest.raises(ValidationError):
        Fix(
            execution_before_id="exe_1",
            change_reference="x",
            change_reference_kind="git_sha",
            fix_evidence_status="trusted",
        )


def test_retest_and_implementation_version_required_fields() -> None:
    """Retest and ImplementationVersion require their identifying fields."""
    retest = Retest(fix_id="fix_1", execution_after_id="exe_2", equivalence_ok=True)
    assert retest.equivalence_ok is True
    impl = ImplementationVersion(execution_id="exe_1", label="buggy")
    assert impl.change_reference is None  # a label alone is insufficient proof
    with pytest.raises(ValidationError):
        Retest(fix_id="fix_1", execution_after_id="exe_2")  # missing equivalence_ok
    with pytest.raises(ValidationError):
        ImplementationVersion(execution_id="exe_1")  # missing label


def test_run_manifest_required_fields() -> None:
    """RunManifest requires its immutable identity/digest fields."""
    mft = RunManifest(
        execution_id="exe_1",
        task_identity="task_x",
        contract_id="ctr_1",
        contract_version="1",
        logical_input_digest="d1",
        fault_config_digest="d2",
        fault_seed=42,
        implementation_version_label="buggy",
        report_db_identity="run-uuid",
        created_at=TS,
    )
    assert mft.fault_seed == 42
    assert mft.source_digest is None
    with pytest.raises(ValidationError):
        RunManifest(
            execution_id="exe_1",
            task_identity="task_x",
            contract_id="ctr_1",
            contract_version="1",
            logical_input_digest="d1",
            fault_config_digest="d2",
            # fault_seed missing
            implementation_version_label="buggy",
            report_db_identity="run-uuid",
            created_at=TS,
        )


def test_record_identity_prefixes_and_uniqueness() -> None:
    """Each record mints a unique, correctly-prefixed ULID id."""
    claim = ExecutionClaim(
        execution_id="exe_1",
        reported_status="success",
        capture_ts=TS,
        ingestion_seq=1,
        ingestion_ts=TS,
    )
    obs_a = _observation()
    obs_b = _observation()
    tli = ToolInvocation(
        execution_id="exe_1",
        tool_name="t",
        attempt_number=1,
        outcome="committed",
        capture_ts=TS,
        ingestion_seq=1,
        ingestion_ts=TS,
    )
    fnd = VerificationFinding(
        execution_id="exe_1", kind="support", classification="Recorded_Fact", note=""
    )
    vdt = OutcomeVerdictRecord(
        execution_id="exe_1",
        verdict="VERIFIED",
        evaluation_time=TS,
        seq_cutoff=0,
        recorded_at=TS,
    )
    aln = ClaimAlignmentRecord(execution_id="exe_1", alignment="MATCH", recorded_at=TS)
    fix = Fix(execution_before_id="exe_1", change_reference="s", change_reference_kind="git_sha")
    retest = Retest(fix_id="fix_1", execution_after_id="exe_2", equivalence_ok=True)
    mft = RunManifest(
        execution_id="exe_1",
        task_identity="t",
        contract_id="ctr_1",
        contract_version="1",
        logical_input_digest="d1",
        fault_config_digest="d2",
        fault_seed=1,
        implementation_version_label="buggy",
        report_db_identity="run",
        created_at=TS,
    )

    assert claim.id.startswith(EXECUTION_CLAIM_ID_PREFIX)
    assert obs_a.id.startswith(OBSERVATION_ID_PREFIX)
    assert tli.id.startswith(TOOL_INVOCATION_ID_PREFIX)
    assert fnd.id.startswith(VERIFICATION_FINDING_ID_PREFIX)
    assert vdt.id.startswith(OUTCOME_VERDICT_ID_PREFIX)
    assert aln.id.startswith(CLAIM_ALIGNMENT_ID_PREFIX)
    assert fix.id.startswith(FIX_ID_PREFIX)
    assert retest.id.startswith(RETEST_ID_PREFIX)
    assert mft.id.startswith(RUN_MANIFEST_ID_PREFIX)

    # distinct instances get distinct ids
    assert obs_a.id != obs_b.id


def test_three_time_concepts_are_distinct_fields() -> None:
    """Capture, logical ingestion marker, and audit time are separate fields."""
    capture = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)
    ingest = datetime(2025, 1, 1, 0, 0, 1, tzinfo=UTC)
    audit = datetime(2025, 6, 1, 9, 30, 0, tzinfo=UTC)
    obs = _observation(capture_ts=capture, ingestion_ts=ingest, ingestion_seq=7, audit_ts=audit)
    assert obs.capture_ts == capture
    assert obs.ingestion_ts == ingest
    assert obs.ingestion_seq == 7
    assert obs.audit_ts == audit
    # audit_ts is optional / display-only
    assert _observation().audit_ts is None
