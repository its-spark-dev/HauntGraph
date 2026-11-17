"""Evidence and verdict record models (Pydantic v2) — Task 2.2.

This module implements the *model layer only* for every distinct evidence and
verdict record type in the design's Data Models section:

* :class:`ExecutionClaim` (``clm_``) — an Execution's self-report.
* :class:`Observation` (``obs_``) — an independent capture carrying the
  ``observation_type`` discriminator the verdict engine iterates on.
* :class:`ToolInvocation` (``tli_``) — one record per tool attempt.
* :class:`VerificationFinding` (``fnd_``) — nullable ``condition_id`` and a
  possibly-empty ``observation_ids`` list (evidence-gap findings reference zero
  Observations).
* :class:`OutcomeVerdictRecord` (``vdt_``) — one immutable append-only row per
  evaluation.
* :class:`ClaimAlignmentRecord` (``aln_``) — derived alignment history row.
* :class:`RunManifest` (``mft_``) — the immutable per-Execution manifest.
* :class:`Fix`, :class:`Retest`, :class:`ImplementationVersion` — Fix & Retest
  provenance records.

**Record separation (design guardrail).** Each record is a *distinct* class with
no shared base that would allow cross-casting: a claim can never be constructed
as an Observation, and vice-versa. They all subclass :class:`pydantic.BaseModel`
directly.

**Three time concepts, kept explicit on every time-bearing record:**

1. **Logical capture time** (``capture_ts``) — Virtual_Clock domain; drives all
   Observation_Window satisfaction/contradiction timing.
2. **Logical ingestion marker** (``ingestion_seq`` monotonic + logical
   ``ingestion_ts``) — the engine's as-of visibility boundary.
3. **Wall-clock audit time** (``audit_ts``) — display/audit ONLY; never an input
   to any verdict comparison.

Scope note: this is the model layer only. The monotonic assignment of
``ingestion_seq`` at store-write, insert-only manifest enforcement, and all
verdict/aggregation logic belong to later tasks (3.x, 5.x, 6.x, 7.x).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from hauntgraph.models.enums import (
    ChangeReferenceKind,
    ClaimAlignment,
    EvidenceClassification,
    FindingKind,
    FixEvidenceStatus,
    ObservationStatus,
    ObservationType,
    PerConditionResult,
    ReportedStatus,
    ToolOutcome,
    Verdict,
)
from hauntgraph.models.ids import (
    new_claim_alignment_id,
    new_execution_claim_id,
    new_fix_id,
    new_observation_id,
    new_outcome_verdict_id,
    new_retest_id,
    new_run_manifest_id,
    new_tool_invocation_id,
    new_verification_finding_id,
)


class ExecutionClaim(BaseModel):
    """An Execution's self-reported outcome (``clm_<ulid>``).

    A claim is strictly separate from an :class:`Observation`: it records what
    the agent *says* happened, never an independently captured fact. Its
    ``reported_status`` is a closed enum that keeps ``unknown``/``non_terminal``
    distinct so they can feed NOT_ASSESSABLE alignment later.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_execution_claim_id)
    execution_id: str = Field(min_length=1)
    reported_status: ReportedStatus
    #: Allowlisted/redacted detail. A plain dict placeholder for now.
    detail: dict = Field(default_factory=dict)
    #: LOGICAL (Virtual_Clock) capture time.
    capture_ts: datetime
    #: Monotonic per-store logical ingestion marker (as-of boundary).
    ingestion_seq: int
    #: LOGICAL ingestion time (Virtual_Clock now() at store-write).
    ingestion_ts: datetime
    #: Wall-clock audit time; display/audit ONLY, never a verdict input.
    audit_ts: datetime | None = None


class Observation(BaseModel):
    """An independently captured fact about a condition (``obs_<ulid>``).

    The ``observation_type`` discriminator is what the verdict engine iterates
    on (never ``Finding.kind``). ``source`` is set by the independent checker
    and must be non-empty — a self-declared source from the claim side is never
    sufficient. ``provisional_negative`` and ``authoritative_negative`` are kept
    distinct so only an authoritative negative can establish a VIOLATION.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_observation_id)
    execution_id: str = Field(min_length=1)
    #: Nullable: an Observation may not be tied to a specific condition.
    condition_id: str | None = None
    #: Non-empty; set by the independent checker (independent capture).
    source: str = Field(min_length=1)
    #: The discriminator the engine branches on.
    observation_type: ObservationType
    #: LOGICAL (Virtual_Clock) capture time; drives window timing.
    capture_ts: datetime
    #: Monotonic per-store logical ingestion marker (as-of boundary).
    ingestion_seq: int
    #: LOGICAL ingestion time (Virtual_Clock now() at store-write).
    ingestion_ts: datetime
    #: Wall-clock audit time; display/audit ONLY, never a verdict input.
    audit_ts: datetime | None = None
    #: Scenario/lab data flag, TRI-STATE at the model boundary. ``None`` (default)
    #: means "derive from the server-controlled ``execution.is_fixture`` row at
    #: insert time". An explicit bool must equal the execution's value or the
    #: repository rejects the insert (``FixtureClassificationError``). The STORED
    #: and read-back value is always a bool, and it is covered by the provenance MAC.
    is_fixture: bool | None = None
    #: Untrusted-timestamp Observations are excluded from verdict logic.
    timestamp_trusted: bool = True
    #: Exactly one classification; an Unknown/Hypothesis is never a Recorded_Fact.
    classification: EvidenceClassification
    #: Only ``active`` Observations are evaluated; others are retained, not deleted.
    status: ObservationStatus = "active"
    #: Allowlisted/redacted payload. A plain dict placeholder for now.
    payload: dict = Field(default_factory=dict)
    #: Task 6.4 server-controlled provenance tag. ``None`` unless the repository's
    #: trusted checker path stamped it. NEVER trusted from the model alone: the
    #: generic insert discards these, and identity is derived only after the
    #: repository's verifier validates ``provenance_mac``.
    producer_id: str | None = None
    source_of_truth_id: str | None = None
    snapshot_id: str | None = None
    #: sha256 digest binding this observation to ONE (condition, contract
    #: version, predicate) proposition; see ``engine.identity.condition_binding_digest``.
    condition_binding: str | None = None
    provenance_mac: str | None = None


class ToolInvocation(BaseModel):
    """One tool attempt within an Execution (``tli_<ulid>``).

    One record is produced per attempt; ``outcome`` is a closed enum over
    ``committed``/``failed``/``rolled_back``.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_tool_invocation_id)
    execution_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)
    #: 1-based per execution.
    attempt_number: int = Field(ge=1)
    outcome: ToolOutcome
    #: LOGICAL (Virtual_Clock) capture time.
    capture_ts: datetime
    #: Monotonic per-store logical ingestion marker (as-of boundary).
    ingestion_seq: int
    #: LOGICAL ingestion time.
    ingestion_ts: datetime
    #: Wall-clock audit time; display/audit ONLY, never a verdict input.
    audit_ts: datetime | None = None


class VerificationFinding(BaseModel):
    """A recorded finding about an Execution/condition (``fnd_<ulid>``).

    ``condition_id`` is NULLABLE — execution-scoped findings (e.g.
    ``conflicting_claims``) set it ``None``. ``observation_ids`` MAY be empty for
    evidence-gap findings that reference zero Observations.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_verification_finding_id)
    execution_id: str = Field(min_length=1)
    #: NULL for execution-scoped findings.
    condition_id: str | None = None
    #: May be empty for evidence-gap findings.
    observation_ids: list[str] = Field(default_factory=list)
    kind: FindingKind
    classification: EvidenceClassification
    note: str = ""


class OutcomeVerdictRecord(BaseModel):
    """One immutable append-only verdict row per evaluation (``vdt_<ulid>``).

    Stamped with the logical ``evaluation_time`` and the ``seq_cutoff`` (logical
    ingestion boundary) that produced it, plus an append-only ``recorded_at``
    history marker.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_outcome_verdict_id)
    execution_id: str = Field(min_length=1)
    verdict: Verdict
    #: condition_id -> per-condition result.
    per_condition: dict[str, PerConditionResult] = Field(default_factory=dict)
    #: LOGICAL evaluation time (Virtual_Clock now()) at which this was computed.
    evaluation_time: datetime
    #: Logical ingestion boundary admitted as of this evaluation.
    seq_cutoff: int
    #: Append-only history marker.
    recorded_at: datetime


class ClaimAlignmentRecord(BaseModel):
    """Derived claim-vs-verdict alignment history row (``aln_<ulid>``).

    Derived after and independently of the Outcome_Verdict; it never feeds the
    verdict.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_claim_alignment_id)
    execution_id: str = Field(min_length=1)
    alignment: ClaimAlignment
    #: Append-only history marker.
    recorded_at: datetime


class Fix(BaseModel):
    """A recorded fix tied to a before-Execution (``fix_<ulid>``).

    ``fix_evidence_status`` is server-verified; only ``verified_git`` proves a
    genuine development-time fix. A client label/SHA alone is ``unverified``.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_fix_id)
    execution_before_id: str = Field(min_length=1)
    #: Claimed Git commit SHA or diff hash.
    change_reference: str = Field(min_length=1)
    change_reference_kind: ChangeReferenceKind
    fix_evidence_status: FixEvidenceStatus = "unverified"


class Retest(BaseModel):
    """A retest run that a :class:`Fix` drives (``rtt_<ulid>``)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_retest_id)
    fix_id: str = Field(min_length=1)
    execution_after_id: str = Field(min_length=1)
    #: Whether task/contract/inputs/fault were held constant.
    equivalence_ok: bool


class ImplementationVersion(BaseModel):
    """The implementation version recorded for an Execution.

    A ``label`` alone is insufficient proof of a fix; ``change_reference`` is
    optional and is confirmed from server-controlled evidence elsewhere.
    """

    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    change_reference: str | None = None


class RunManifest(BaseModel):
    """Immutable per-Execution record of exactly what was run (``mft_<ulid>``).

    Written once at run start; never updated (insert-only enforcement is a later
    store task). The single source of truth for before/after equivalence; the
    equivalence check reads manifests directly and never trusts client free text.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_run_manifest_id)
    execution_id: str = Field(min_length=1)
    #: Stable id of the task definition.
    task_identity: str = Field(min_length=1)
    contract_id: str = Field(min_length=1)
    contract_version: str = Field(min_length=1)
    #: Hash of canonicalized logical inputs.
    logical_input_digest: str = Field(min_length=1)
    #: Hash of the fault-injection configuration.
    fault_config_digest: str = Field(min_length=1)
    #: Seed for deterministic fault injection.
    fault_seed: int
    #: Implementation version label.
    implementation_version_label: str = Field(min_length=1)
    #: Hash of the implementation source (diff/source); optional.
    source_digest: str | None = None
    #: git_sha | diff_hash, if a Fix was recorded.
    change_reference: str | None = None
    #: run_uuid of the run-scoped report DB.
    report_db_identity: str = Field(min_length=1)
    created_at: datetime
