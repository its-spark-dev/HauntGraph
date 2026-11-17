"""Server-side projections from stored records to response schemas (Task 12.1)."""

from __future__ import annotations

from hauntgraph.api.schemas import (
    AlignmentHistoryEntry,
    AlignmentRecordView,
    ClaimView,
    EvaluationHistoryEntry,
    EvidenceView,
    FindingView,
    ObservationView,
    ProvenanceView,
    ToolInvocationView,
    VerdictRecordView,
    VerdictView,
)
from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.models.evidence import (
    ClaimAlignmentRecord,
    Observation,
    OutcomeVerdictRecord,
    VerificationFinding,
)
from hauntgraph.store.repository import EvidenceRepository, ProvenanceVerifier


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
    return EvidenceView(
        execution_id=execution_id,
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
    return VerdictView(
        execution_id=execution_id,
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
