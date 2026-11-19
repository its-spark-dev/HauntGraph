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
from hauntgraph.models.evidence import RunManifest

MAX_SEED = 2_147_483_647
ID_PATTERN = r"^exe_[0-9A-Za-z]{26}$"
RETEST_ID_PATTERN = r"^rtt_[0-9A-Za-z]{26}$"

FIXTURE_NOTICE = "Laboratory fixture data from the Fault_Lab; not a real-world observation."


def fixture_notice_for(is_fixture: bool) -> str | None:
    """The ONE notice rule: present exactly when the stored execution row is a fixture.

    ``is_fixture`` always comes from the trusted server-side execution row (never from
    request input), so a real (non-fixture) execution is never labelled as laboratory data.
    """
    return FIXTURE_NOTICE if is_fixture else None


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
    fixture_notice: str | None = None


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
    #: Which Virtual_Clock backing the server used for the run, recorded at run time from
    #: the clock instance (never client input). ``manual``: logical clock advanced
    #: arithmetically; ``accelerated``: accelerated laboratory clock; ``real_time``:
    #: wall clock; ``unknown``: not recorded (older stores). Display only.
    clock_backing: Literal["manual", "accelerated", "real_time", "unknown"] = "unknown"
    fixture_notice: str | None = None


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


class ManifestView(RunManifest):
    """``GET /executions/{id}/manifest``: the stored manifest plus the fixture label."""

    is_fixture: bool
    fixture_notice: str | None = None


class EvidenceView(BaseModel):
    execution_id: str
    #: From the execution row; covers claims, tool invocations and findings, which carry no
    #: per-item flag (observations carry their own ``is_fixture``).
    is_fixture: bool
    fixture_notice: str | None = None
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
    fixture_notice: str | None = None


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
    fix_retest_id: str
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
    retest_outcome: str
    retest_gate_reason: str
    fixture_notice: str | None = None


# --- evidence graph and event timeline (Task 12.2) ----------------------------------
GRAPH_SCHEMA_VERSION = "hauntgraph.graph.v1"
EVENTS_SCHEMA_VERSION = "hauntgraph.events.v1"
RecordKind = Literal[
    "execution",
    "manifest",
    "contract_condition",
    "claim",
    "tool_invocation",
    "observation",
    "finding",
    "verdict",
    "alignment",
]
EvidenceRole = Literal[
    "source",
    "reported_claim",
    "agent_tool_event",
    "independent_observation",
    "derived_finding",
    "derived_verdict",
    "derived_alignment",
]
#: Small, kind-specific, scalar-only projection of the stored record (never a raw
#: payload, provenance tag or path).
NodeData = dict[str, str | int | bool | None]


class AsOfView(BaseModel):
    """Describes an ``?as_of_seq=N`` historical view.
    ``applies_to`` kinds are kept only if their logical ingestion marker is ``<= seq``
    (verdict rows: ``seq_cutoff <= seq``). ``excluded_kinds`` carry no logical ingestion
    marker, so they cannot be placed in the past and are omitted. ``unfiltered_kinds``
    are immutable structural records that are always present.
    """

    seq: int
    applies_to: list[str]
    excluded_kinds: list[str]
    unfiltered_kinds: list[str]


class GraphNode(BaseModel):
    """One stored record. ``id`` IS the stored record id (so it always resolves)."""

    id: str
    kind: RecordKind
    label: str
    evidence_role: EvidenceRole
    #: Verdict/alignment rows only: is this the current authoritative row?
    is_current: bool | None = None
    is_fixture: bool | None = None
    data: NodeData


class GraphEdge(BaseModel):
    """A relation proved by a stored reference.
    Edges exist ONLY where the store holds the reference named in ``basis_detail``.
    No causality is implied or invented: there is NO tool_invocation->claim,
    claim->observation, verdict->finding, alignment->verdict or attempt->attempt edge,
    because none of those references is stored.
    """

    id: str
    source: str
    target: str
    relation: str
    basis: Literal["stored_reference"] = "stored_reference"
    basis_detail: str


class CurrentIds(BaseModel):
    """Ids of the current authoritative rows over the FULL history (not as-of)."""

    verdict_record_id: str | None
    alignment_record_id: str | None


class GraphView(BaseModel):
    execution_id: str
    schema_version: Literal["hauntgraph.graph.v1"] = "hauntgraph.graph.v1"
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    current: CurrentIds
    as_of: AsOfView | None = None
    fixture_notice: str | None = None


class EventFlags(BaseModel):
    #: The observation's capture timestamp is not trusted (shown, never reordered).
    untrusted_timestamp: bool = False
    #: Captured after the condition's window expiry (execution start_ts + window_ms).
    #: False when not computable from stored data.
    late_capture: bool = False
    #: Observation status is not ``active`` (as stored, or as of ``as_of_seq``).
    superseded: bool = False


class EventOrdering(BaseModel):
    primary: Literal["logical_time"] = "logical_time"
    tie_break: Literal["record_id (ULID)"] = "record_id (ULID)"
    wall_clock_used: Literal[False] = False


class TimelineEvent(BaseModel):
    record_id: str
    kind: RecordKind
    evidence_role: EvidenceRole
    label: str
    logical_time: datetime
    #: Which stored field supplied ``logical_time``.
    time_basis: Literal["capture_ts", "evaluation_time", "recorded_at", "created_at"]
    ingestion_seq: int | None
    is_current: bool | None = None
    is_fixture: bool | None = None
    flags: EventFlags
    data: NodeData


class EventsView(BaseModel):
    execution_id: str
    schema_version: Literal["hauntgraph.events.v1"] = "hauntgraph.events.v1"
    events: list[TimelineEvent]
    ordering: EventOrdering = EventOrdering()
    current: CurrentIds
    as_of: AsOfView | None = None
    fixture_notice: str | None = None
