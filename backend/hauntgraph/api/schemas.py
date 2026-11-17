"""Request and response schemas for the REST API (Task 12.1).

Request models forbid extra fields and carry no path, SQL, observation,
provenance tag, ``is_fixture``, verdict or alignment field. Response models are
explicit projections: observations never include ``provenance_mac``; they carry
a server-computed ``provenance.verified`` flag instead.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hauntgraph.engine.git_verify import is_valid_sha
from hauntgraph.faultlab.phantom_success import DEFAULT_FAULT_SEED

MAX_SEED = 2_147_483_647
ID_PATTERN = r"^exe_[0-9A-Za-z]{26}$"

FIXTURE_NOTICE = "Laboratory fixture data from the Fault_Lab; not a real-world observation."


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- requests -------------------------------------------------------------------


class PredicateCreate(_Strict):
    operator: Literal["exists", "not_exists", "equals", "not_equals", "greater_than", "less_than"]
    expected: str | int | float | bool | None = None
    description: str | None = Field(default=None, max_length=512)


class ConditionCreate(_Strict):
    # Deliberately unbounded here: the engine validator owns the R1.3/R1.5 messages.
    observable_source: str = Field(max_length=2048)
    predicate: PredicateCreate
    observation_window_ms: int = Field(default=5000, gt=0, le=86_400_000)
    required: bool = True


class OutcomeContractCreate(_Strict):
    """Body of ``POST /contracts``. Ids are minted by the server."""

    name: str = Field(max_length=1024)
    version: str = Field(default="1", min_length=1, max_length=64)
    conditions: list[ConditionCreate] = Field(default_factory=list, max_length=1000)


class ScenarioRunRequest(_Strict):
    impl: Literal["buggy", "corrected"]
    fault: Literal["on", "off"] = "on"
    seed: Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)] = DEFAULT_FAULT_SEED


class FixRetestRequest(_Strict):
    before_execution_id: str = Field(pattern=ID_PATTERN)
    after_execution_id: str = Field(pattern=ID_PATTERN)
    claimed_change_reference: str | None = Field(default=None, max_length=40)
    prove_fix: bool = False

    @field_validator("claimed_change_reference")
    @classmethod
    def _valid_ref(cls, value: str | None) -> str | None:
        if value is not None and not is_valid_sha(value):
            raise ValueError("claimed_change_reference must be a 7-40 character hex commit id")
        return value


# --- responses ------------------------------------------------------------------


class ExecutionRef(BaseModel):
    execution_id: str
    report_db_identity: str
    scenario: str
    impl: str
    implementation_version_label: str
    fault: Literal["on", "off"]
    seed: int
    is_fixture: bool
    contract_id: str
    contract_version: str


class ExecutionDetail(BaseModel):
    execution_id: str
    contract_id: str
    contract_version: str
    scenario: str | None
    implementation_version_label: str | None
    is_fixture: bool
    start_ts: datetime | None
    end_ts: datetime | None
    report_db_identity: str | None
    fixture_notice: str = FIXTURE_NOTICE


class ClaimView(BaseModel):
    id: str
    execution_id: str
    reported_status: str
    detail: dict[str, Any]
    capture_ts: datetime
    ingestion_seq: int
    #: A claim is the agent's own report and never evidence of the outcome.
    trust: Literal["untrusted_self_report"] = "untrusted_self_report"


class ProvenanceView(BaseModel):
    producer_id: str | None
    source_of_truth_id: str | None
    snapshot_id: str | None
    condition_binding: str | None
    #: Computed server-side against the store's key; the MAC itself is never exposed.
    verified: bool


class ObservationView(BaseModel):
    id: str
    execution_id: str
    condition_id: str | None
    source: str
    observation_type: str
    classification: str
    status: str
    is_fixture: bool | None
    timestamp_trusted: bool
    capture_ts: datetime
    ingestion_seq: int
    ingestion_ts: datetime
    audit_ts: datetime | None
    payload: dict[str, Any]
    provenance: ProvenanceView


class ToolInvocationView(BaseModel):
    id: str
    execution_id: str
    tool_name: str
    attempt_number: int
    outcome: str
    capture_ts: datetime
    ingestion_seq: int


class FindingView(BaseModel):
    id: str
    execution_id: str
    kind: str
    classification: str
    condition_id: str | None
    observation_ids: list[str]
    note: str


class EvidenceView(BaseModel):
    execution_id: str
    claims: list[ClaimView]
    observations: list[ObservationView]
    tool_invocations: list[ToolInvocationView]
    findings: list[FindingView]


class VerdictRecordView(BaseModel):
    """One verdict row. It is specific to ITS OWN ``(evaluation_time, seq_cutoff)``."""

    id: str
    verdict: str
    per_condition: dict[str, str]
    evaluation_time: datetime
    seq_cutoff: int
    recorded_at: datetime


class AlignmentRecordView(BaseModel):
    id: str
    alignment: str
    recorded_at: datetime


class EvaluationHistoryEntry(VerdictRecordView):
    """A historical evaluation. ``is_current`` marks the row selected as current."""

    is_current: bool


class AlignmentHistoryEntry(AlignmentRecordView):
    is_current: bool


class VerdictView(BaseModel):
    """Current state is separated from the append-only histories.

    * ``current_verdict`` / ``current_alignment``: the authoritative state, selected
      server-side (greatest evaluation_time, seq_cutoff, id; latest alignment).
    * ``evaluation_history``: every verdict row, each valid only for its own
      evaluation. ``alignment_history``: every alignment row.

    An execution with no verdict yet returns 200 with null current fields and
    empty histories.
    """

    execution_id: str
    current_verdict: VerdictRecordView | None
    current_alignment: AlignmentRecordView | None
    evaluation_history: list[EvaluationHistoryEntry]
    alignment_history: list[AlignmentHistoryEntry]
    execution_findings: list[FindingView]
    fixture_notice: str = FIXTURE_NOTICE


class FieldMatchView(BaseModel):
    field: str
    before: Any
    after: Any
    matches: bool


class EquivalenceView(BaseModel):
    equivalent: bool
    field_matches: dict[str, bool]
    field_details: list[FieldMatchView]
    before_digest: str
    after_digest: str


class FixRetestSide(BaseModel):
    execution_id: str
    implementation_version_label: str | None
    report_db_identity: str
    is_fixture: bool
    current_verdict: VerdictRecordView | None
    current_alignment: AlignmentRecordView | None
    observation_ids: list[str]
    finding_ids: list[str]


class FixRetestComparison(BaseModel):
    before_execution_id: str
    after_execution_id: str
    before: FixRetestSide
    after: FixRetestSide
    equivalence_ok: bool
    equivalence: EquivalenceView
    source_changed: bool
    fix_case: str
    fix_evidence_status: str
    git_confirmed: bool
    claimed_change_reference: str | None
    reason: str
    proof_requested_but_unverified: bool
    fixture_notice: str = FIXTURE_NOTICE
