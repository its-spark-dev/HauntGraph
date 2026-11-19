"""Server-side projections from stored records to response schemas (Task 12.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from hauntgraph.api.schemas import (
    AlignmentHistoryEntry,
    AlignmentRecordView,
    AsOfView,
    ClaimView,
    CurrentIds,
    EvaluationHistoryEntry,
    EventFlags,
    EventsView,
    EvidenceRole,
    EvidenceView,
    FindingView,
    GraphEdge,
    GraphNode,
    GraphView,
    NodeData,
    ObservationView,
    ProvenanceView,
    RecordKind,
    TimelineEvent,
    ToolInvocationView,
    VerdictRecordView,
    VerdictView,
    fixture_notice_for,
)
from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.evidence import (
    ClaimAlignmentRecord,
    ExecutionClaim,
    Observation,
    OutcomeVerdictRecord,
    RunManifest,
    ToolInvocation,
    VerificationFinding,
)
from hauntgraph.store.repository import EvidenceRepository, ExecutionRow, ProvenanceVerifier


def verdict_record_view(v: OutcomeVerdictRecord) -> VerdictRecordView:
    return VerdictRecordView(
        id=v.id,
        verdict=v.verdict,
        per_condition=dict(v.per_condition),
        evaluation_time=v.evaluation_time,
        seq_cutoff=v.seq_cutoff,
        recorded_at=v.recorded_at,
    )


def alignment_record_view(a: ClaimAlignmentRecord) -> AlignmentRecordView:
    return AlignmentRecordView(id=a.id, alignment=a.alignment, recorded_at=a.recorded_at)


def finding_view(f: VerificationFinding) -> FindingView:
    return FindingView(
        id=f.id,
        execution_id=f.execution_id,
        kind=f.kind,
        classification=f.classification,
        condition_id=f.condition_id,
        observation_ids=list(f.observation_ids),
        note=f.note,
    )


def observation_view(o: Observation, verifier: ProvenanceVerifier) -> ObservationView:
    """Project an Observation. The MAC is dropped; ``verified`` is computed here."""
    return ObservationView(
        id=o.id,
        execution_id=o.execution_id,
        condition_id=o.condition_id,
        source=o.source,
        observation_type=o.observation_type,
        classification=o.classification,
        status=o.status,
        is_fixture=o.is_fixture,
        timestamp_trusted=o.timestamp_trusted,
        capture_ts=o.capture_ts,
        ingestion_seq=o.ingestion_seq,
        ingestion_ts=o.ingestion_ts,
        audit_ts=o.audit_ts,
        payload=dict(o.payload),
        provenance=ProvenanceView(
            producer_id=o.producer_id,
            source_of_truth_id=o.source_of_truth_id,
            snapshot_id=o.snapshot_id,
            condition_binding=o.condition_binding,
            verified=verifier.verify(o),
        ),
    )


def evidence_view(repo: EvidenceRepository, execution_id: str) -> EvidenceView:
    verifier = repo.provenance_verifier()
    row = repo.get_execution(execution_id)
    is_fixture = bool(row.is_fixture) if row is not None else False
    return EvidenceView(
        execution_id=execution_id,
        is_fixture=is_fixture,
        fixture_notice=fixture_notice_for(is_fixture),
        claims=[
            ClaimView(
                id=c.id,
                execution_id=c.execution_id,
                reported_status=c.reported_status,
                detail=dict(c.detail),
                capture_ts=c.capture_ts,
                ingestion_seq=c.ingestion_seq,
            )
            for c in repo.list_claims(execution_id)
        ],
        observations=[observation_view(o, verifier) for o in repo.list_observations(execution_id)],
        tool_invocations=[
            ToolInvocationView(
                id=t.id,
                execution_id=t.execution_id,
                tool_name=t.tool_name,
                attempt_number=t.attempt_number,
                outcome=t.outcome,
                capture_ts=t.capture_ts,
                ingestion_seq=t.ingestion_seq,
            )
            for t in repo.list_tool_invocations(execution_id)
        ],
        findings=[finding_view(f) for f in repo.list_findings(execution_id)],
    )


def current_state(
    repo: EvidenceRepository, execution_id: str
) -> tuple[VerdictRecordView | None, AlignmentRecordView | None]:
    """The authoritative current verdict and alignment, selected server-side."""
    current = select_current(VerdictHistoryWriter(repo.connection).history(execution_id))
    latest = select_latest_alignment(repo.list_alignments(execution_id))
    return (
        verdict_record_view(current) if current else None,
        alignment_record_view(latest) if latest else None,
    )


def verdict_view(repo: EvidenceRepository, execution_id: str) -> VerdictView:
    history = VerdictHistoryWriter(repo.connection).history(execution_id)
    current = select_current(history)
    alignments = repo.list_alignments(execution_id)
    latest = select_latest_alignment(alignments)
    row = repo.get_execution(execution_id)
    return VerdictView(
        execution_id=execution_id,
        fixture_notice=fixture_notice_for(row is not None and row.is_fixture),
        current_verdict=verdict_record_view(current) if current else None,
        current_alignment=alignment_record_view(latest) if latest else None,
        evaluation_history=[
            EvaluationHistoryEntry(
                **verdict_record_view(v).model_dump(),
                is_current=current is not None and v.id == current.id,
            )
            for v in history
        ],
        alignment_history=[
            AlignmentHistoryEntry(
                **alignment_record_view(a).model_dump(),
                is_current=latest is not None and a.id == latest.id,
            )
            for a in alignments
        ],
        execution_findings=[finding_view(f) for f in repo.list_findings(execution_id)],
    )


# --- evidence graph and event timeline (Task 12.2) ----------------------------------
#: Stable node ordering: kind order, then stored record id.
KIND_ORDER: tuple[RecordKind, ...] = (
    "execution",
    "manifest",
    "contract_condition",
    "claim",
    "tool_invocation",
    "observation",
    "finding",
    "verdict",
    "alignment",
)
#: The ONLY (source_kind, target_kind, relation) triples the graph may contain. Each is
#: backed by the stored reference named in ``basis_detail``; nothing else is emitted.
ALLOWED_EDGE_TRIPLES: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("execution", "manifest", "has_manifest"),
        ("execution", "contract_condition", "governed_by"),
        ("execution", "claim", "recorded_claim"),
        ("execution", "tool_invocation", "recorded_tool_invocation"),
        ("execution", "observation", "recorded_observation"),
        ("execution", "finding", "recorded_finding"),
        ("execution", "verdict", "recorded_verdict"),
        ("execution", "alignment", "recorded_alignment"),
        ("observation", "contract_condition", "observes"),
        ("finding", "contract_condition", "concerns"),
        ("finding", "observation", "cites"),
        ("verdict", "contract_condition", "evaluated"),
    }
)
#: Kinds that carry a logical ingestion marker and so can be placed as-of a sequence.
AS_OF_APPLIES_TO = ["claim", "tool_invocation", "observation", "verdict"]
_GRAPH_AS_OF_EXCLUDED = ["finding", "alignment"]
_GRAPH_AS_OF_UNFILTERED = ["execution", "manifest", "contract_condition"]
_EVENTS_AS_OF_EXCLUDED = ["finding", "alignment", "manifest"]
_EVENTS_AS_OF_UNFILTERED: list[str] = []
_LABEL_MAX = 80


def _short(text: str) -> str:
    return text if len(text) <= _LABEL_MAX else text[: _LABEL_MAX - 1] + "…"


@dataclass
class _Rec:
    """One stored record projected for both the graph and the timeline."""

    id: str
    kind: RecordKind
    role: EvidenceRole
    label: str
    data: NodeData
    is_current: bool | None = None
    is_fixture: bool | None = None
    logical_time: datetime | None = None
    time_basis: str | None = None
    ingestion_seq: int | None = None
    flags: EventFlags = field(default_factory=EventFlags)


@dataclass
class _Edge:
    kind_pair: tuple[RecordKind, RecordKind]
    source: str
    target: str
    relation: str
    basis_detail: str


@dataclass
class _Loaded:
    recs: list[_Rec]
    edges: list[_Edge]
    current: CurrentIds
    fixture_notice: str | None = None


def _load(repo: EvidenceRepository, execution_id: str, as_of_seq: int | None) -> _Loaded:
    """Read every record of an execution (read-only) and project it."""
    row = repo.get_execution(execution_id)
    assert row is not None
    manifest = repo.get_manifest(execution_id)
    contract = repo.get_contract(row.contract_id)
    conditions: dict[str, ContractCondition] = (
        {c.id: c for c in contract.conditions} if contract else {}
    )
    verifier = repo.provenance_verifier()
    history = VerdictHistoryWriter(repo.connection).history(execution_id)
    current_verdict = select_current(history)
    all_alignments = repo.list_alignments(execution_id)
    current_alignment = select_latest_alignment(all_alignments)
    current = CurrentIds(
        verdict_record_id=current_verdict.id if current_verdict else None,
        alignment_record_id=current_alignment.id if current_alignment else None,
    )

    def visible(seq: int) -> bool:
        return as_of_seq is None or seq <= as_of_seq

    recs: list[_Rec] = [
        _Rec(
            id=row.id,
            kind="execution",
            role="source",
            label=_short(f"{row.scenario or 'execution'} / {row.implementation_version_label}"),
            is_fixture=row.is_fixture,
            data={
                "scenario": row.scenario,
                "implementation_version_label": row.implementation_version_label,
                "contract_version": row.contract_version,
            },
        )
    ]
    if manifest is not None:
        recs.append(_manifest_rec(manifest, row.is_fixture))
    for cond in conditions.values():
        recs.append(
            _Rec(
                id=cond.id,
                kind="contract_condition",
                role="source",
                label=_short(cond.observable_source),
                data={
                    "observable_source": cond.observable_source,
                    "predicate_operator": cond.predicate.operator,
                    "observation_window_ms": cond.observation_window_ms,
                    "required": cond.required,
                },
            )
        )
    claims = [c for c in repo.list_claims(execution_id) if visible(c.ingestion_seq)]
    tlis = [t for t in repo.list_tool_invocations(execution_id) if visible(t.ingestion_seq)]
    observations = [o for o in repo.list_observations(execution_id) if visible(o.ingestion_seq)]
    recs.extend(_claim_rec(c, row.is_fixture) for c in claims)
    recs.extend(_tli_rec(t, row.is_fixture) for t in tlis)
    for o in observations:
        status = o.status if as_of_seq is None else repo.observation_status_as_of(o.id, as_of_seq)
        recs.append(_obs_rec(o, status, verifier.verify(o), row, conditions))
    findings = [] if as_of_seq is not None else repo.list_findings(execution_id)
    recorded = {
        r["id"]: r["recorded_at"]
        for r in repo.connection.execute(
            "SELECT id, recorded_at FROM verification_finding WHERE execution_id = ?",
            (execution_id,),
        )
    }
    for f in findings:
        recs.append(
            _Rec(
                id=f.id,
                kind="finding",
                role="derived_finding",
                label=_short(f"finding: {f.kind}"),
                is_fixture=row.is_fixture,
                logical_time=datetime.fromisoformat(recorded[f.id]),
                time_basis="recorded_at",
                data={"kind": f.kind, "classification": f.classification, "note": f.note},
            )
        )
    verdicts = [v for v in history if as_of_seq is None or v.seq_cutoff <= as_of_seq]
    for v in verdicts:
        recs.append(
            _Rec(
                id=v.id,
                kind="verdict",
                role="derived_verdict",
                label=f"verdict: {v.verdict}",
                is_current=current_verdict is not None and v.id == current_verdict.id,
                is_fixture=row.is_fixture,
                logical_time=v.evaluation_time,
                time_basis="evaluation_time",
                data={
                    "verdict": v.verdict,
                    "evaluation_time": v.evaluation_time.isoformat(),
                    "seq_cutoff": v.seq_cutoff,
                },
            )
        )
    alignments = [] if as_of_seq is not None else all_alignments
    for a in alignments:
        recs.append(
            _Rec(
                id=a.id,
                kind="alignment",
                role="derived_alignment",
                label=f"alignment: {a.alignment}",
                is_current=current_alignment is not None and a.id == current_alignment.id,
                is_fixture=row.is_fixture,
                logical_time=a.recorded_at,
                time_basis="recorded_at",
                data={"alignment": a.alignment, "recorded_at": a.recorded_at.isoformat()},
            )
        )
    edges = _edges(repo, row.id, manifest, conditions, claims, tlis, observations, findings)
    edges += [
        _Edge(
            ("verdict", "contract_condition"),
            v.id,
            cid,
            "evaluated",
            "outcome_verdict.per_condition",
        )
        for v in verdicts
        for cid in v.per_condition
    ]
    edges += [
        _Edge(
            ("execution", "alignment"),
            row.id,
            a.id,
            "recorded_alignment",
            "claim_alignment.execution_id",
        )
        for a in alignments
    ]
    edges += [
        _Edge(
            ("execution", "verdict"),
            row.id,
            v.id,
            "recorded_verdict",
            "outcome_verdict.execution_id",
        )
        for v in verdicts
    ]
    return _Loaded(
        recs=recs,
        edges=edges,
        current=current,
        fixture_notice=fixture_notice_for(row.is_fixture),
    )


def _manifest_rec(m: RunManifest, is_fixture: bool) -> _Rec:
    return _Rec(
        id=m.id,
        kind="manifest",
        role="source",
        label=_short(f"manifest: {m.implementation_version_label}"),
        is_fixture=is_fixture,
        logical_time=m.created_at,
        time_basis="created_at",
        data={
            "implementation_version_label": m.implementation_version_label,
            "contract_version": m.contract_version,
        },
    )


def _claim_rec(c: ExecutionClaim, is_fixture: bool) -> _Rec:
    return _Rec(
        id=c.id,
        kind="claim",
        role="reported_claim",
        label=f"claim: {c.reported_status}",
        is_fixture=is_fixture,
        logical_time=c.capture_ts,
        time_basis="capture_ts",
        ingestion_seq=c.ingestion_seq,
        data={"reported_status": c.reported_status, "trust": "untrusted_self_report"},
    )


def _tli_rec(t: ToolInvocation, is_fixture: bool) -> _Rec:
    return _Rec(
        id=t.id,
        kind="tool_invocation",
        role="agent_tool_event",
        label=_short(f"{t.tool_name} #{t.attempt_number}: {t.outcome}"),
        is_fixture=is_fixture,
        logical_time=t.capture_ts,
        time_basis="capture_ts",
        ingestion_seq=t.ingestion_seq,
        data={
            "tool_name": t.tool_name,
            "attempt_number": t.attempt_number,
            "outcome": t.outcome,
        },
    )


def _obs_rec(
    o: Observation,
    status: str,
    verified: bool,
    execution: ExecutionRow,
    conditions: dict[str, ContractCondition],
) -> _Rec:
    late = False
    cond = conditions.get(o.condition_id) if o.condition_id else None
    if cond is not None and execution.start_ts is not None:
        expiry = execution.start_ts + timedelta(milliseconds=cond.observation_window_ms)
        late = o.capture_ts > expiry
    return _Rec(
        id=o.id,
        kind="observation",
        role="independent_observation",
        label=_short(f"{o.observation_type} ({status})"),
        is_fixture=o.is_fixture,
        logical_time=o.capture_ts,
        time_basis="capture_ts",
        ingestion_seq=o.ingestion_seq,
        flags=EventFlags(
            untrusted_timestamp=not o.timestamp_trusted,
            late_capture=late,
            superseded=status != "active",
        ),
        data={
            "observation_type": o.observation_type,
            "status": status,
            "timestamp_trusted": o.timestamp_trusted,
            "snapshot_id": o.snapshot_id,
            "provenance_verified": verified,
            "classification": o.classification,
        },
    )


def _edges(
    repo: EvidenceRepository,
    execution_id: str,
    manifest: RunManifest | None,
    conditions: dict[str, ContractCondition],
    claims: list[ExecutionClaim],
    tlis: list[ToolInvocation],
    observations: list[Observation],
    findings: list[VerificationFinding],
) -> list[_Edge]:
    out: list[_Edge] = []
    if manifest is not None:
        out.append(
            _Edge(
                ("execution", "manifest"),
                execution_id,
                manifest.id,
                "has_manifest",
                "run_manifest.execution_id",
            )
        )
    out += [
        _Edge(
            ("execution", "contract_condition"),
            execution_id,
            cid,
            "governed_by",
            "execution.contract_id",
        )
        for cid in conditions
    ]
    out += [
        _Edge(
            ("execution", "claim"),
            execution_id,
            c.id,
            "recorded_claim",
            "execution_claim.execution_id",
        )
        for c in claims
    ]
    out += [
        _Edge(
            ("execution", "tool_invocation"),
            execution_id,
            t.id,
            "recorded_tool_invocation",
            "tool_invocation.execution_id",
        )
        for t in tlis
    ]
    for o in observations:
        out.append(
            _Edge(
                ("execution", "observation"),
                execution_id,
                o.id,
                "recorded_observation",
                "observation.execution_id",
            )
        )
        if o.condition_id is not None:
            out.append(
                _Edge(
                    ("observation", "contract_condition"),
                    o.id,
                    o.condition_id,
                    "observes",
                    "observation.condition_id",
                )
            )
    for f in findings:
        out.append(
            _Edge(
                ("execution", "finding"),
                execution_id,
                f.id,
                "recorded_finding",
                "verification_finding.execution_id",
            )
        )
        if f.condition_id is not None:
            out.append(
                _Edge(
                    ("finding", "contract_condition"),
                    f.id,
                    f.condition_id,
                    "concerns",
                    "verification_finding.condition_id",
                )
            )
        out += [
            _Edge(("finding", "observation"), f.id, oid, "cites", "finding_observation")
            for oid in f.observation_ids
        ]
    return out


def _ulid(record_id: str) -> str:
    """The ULID part of a ``<prefix>_<ulid>`` id (the prefix must not order records)."""
    return record_id.partition("_")[2]


def _kind_rank(kind: str) -> int:
    return KIND_ORDER.index(kind)  # type: ignore[arg-type]


def _as_of(seq: int | None, *, graph: bool) -> AsOfView | None:
    if seq is None:
        return None
    return AsOfView(
        seq=seq,
        applies_to=list(AS_OF_APPLIES_TO),
        excluded_kinds=list(_GRAPH_AS_OF_EXCLUDED if graph else _EVENTS_AS_OF_EXCLUDED),
        unfiltered_kinds=list(_GRAPH_AS_OF_UNFILTERED if graph else _EVENTS_AS_OF_UNFILTERED),
    )


def graph_view(repo: EvidenceRepository, execution_id: str, as_of_seq: int | None) -> GraphView:
    loaded = _load(repo, execution_id, as_of_seq)
    recs = sorted(loaded.recs, key=lambda r: (_kind_rank(r.kind), r.id))
    kinds = {r.id: r.kind for r in recs}
    nodes = [
        GraphNode(
            id=r.id,
            kind=r.kind,
            label=r.label,
            evidence_role=r.role,
            is_current=r.is_current,
            is_fixture=r.is_fixture,
            data=r.data,
        )
        for r in recs
    ]
    edges = sorted(
        (
            GraphEdge(
                id=f"edge:{e.relation}:{e.source}->{e.target}",
                source=e.source,
                target=e.target,
                relation=e.relation,
                basis_detail=e.basis_detail,
            )
            # Never emit a dangling edge: both endpoints must be present nodes.
            for e in loaded.edges
            if e.source in kinds and e.target in kinds
        ),
        key=lambda e: e.id,
    )
    return GraphView(
        execution_id=execution_id,
        nodes=nodes,
        edges=edges,
        current=loaded.current,
        as_of=_as_of(as_of_seq, graph=True),
        fixture_notice=loaded.fixture_notice,
    )


def events_view(repo: EvidenceRepository, execution_id: str, as_of_seq: int | None) -> EventsView:
    loaded = _load(repo, execution_id, as_of_seq)
    timed = [r for r in loaded.recs if r.logical_time is not None]
    if as_of_seq is not None:
        timed = [r for r in timed if r.kind != "manifest"]
    # Logical time only (never wall-clock audit_ts); ULID record id breaks ties.
    timed.sort(key=lambda r: (r.logical_time, _ulid(r.id), r.id))
    events = [
        TimelineEvent(
            record_id=r.id,
            kind=r.kind,
            evidence_role=r.role,
            label=r.label,
            logical_time=r.logical_time,  # type: ignore[arg-type]
            time_basis=r.time_basis,  # type: ignore[arg-type]
            ingestion_seq=r.ingestion_seq,
            is_current=r.is_current,
            is_fixture=r.is_fixture,
            flags=r.flags,
            data=r.data,
        )
        for r in timed
    ]
    return EventsView(
        execution_id=execution_id,
        events=events,
        current=loaded.current,
        as_of=_as_of(as_of_seq, graph=False),
        fixture_notice=loaded.fixture_notice,
    )
