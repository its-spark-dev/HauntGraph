"""Evaluate one stored execution and persist the result idempotently (Task 10.1).

:func:`evaluate_and_persist` reads everything it needs from the Evidence_Store,
reuses the existing engine modules (Stage 1, aggregation, alignment, history
writer) and appends the outcome. Nothing here computes a verdict itself.

Order (fixed): bind the execution's contract version, evaluate Stage 1 per
condition at ``(evaluation_time, seq_cutoff)`` with the repository's provenance
verifier, aggregate to the Outcome_Verdict, and ONLY THEN derive the claim
alignment from that verdict and the persisted claims.

Findings that are persisted (only ones that genuinely arise):

* ``conflict``: ``ConditionEvaluation.conflict_finding``;
* ``evidence_gap`` for excluded untrusted terminal evidence
  (``ConditionEvaluation.untrusted_evidence_finding``);
* ``conflicting_claims`` from ``derive_claim_alignment``;
* ``evidence_gap`` (zero observation ids, ``Unknown``) when a REQUIRED condition
  is PENDING/INCONCLUSIVE with no supporting observations;
* ``checker_error`` when a condition is INCONCLUSIVE because of checker errors
  (no conflict finding), referencing those observations;
* ``support`` (``Deterministic_Finding``) for each condition that is SATISFIED
  or VIOLATION, referencing the supporting observation ids, so the verdict is
  traceable to the evidence behind it.

The recorded alignment always follows the CURRENT verdict (not the evaluation that
ran last), so repeating or back-filling an older evaluation cannot make the current
verdict and current alignment disagree.

Atomicity (behaviour change): persistence of one evaluation is ALL-OR-NOTHING. The
read-only Stage 1 / aggregation work, pinned to ``(evaluation_time, seq_cutoff)``,
runs outside the lock; then ONE ``BEGIN IMMEDIATE`` transaction (see
``EvidenceRepository.write_transaction``) covers verdict dedupe + append, reading the
CURRENT verdict, alignment dedupe + append and every finding insert-once. Concurrent
evaluators on other connections are serialised by SQLite's writer lock, so identical
evaluations add exactly one verdict row, one alignment row and one set of findings,
and a stale evaluation cannot append an alignment that disagrees with a newer current
verdict. A failure while persisting findings (or the alignment) rolls back the verdict
row, alignment row and findings of that evaluation; a retry persists everything.

Idempotence: re-running at the same ``(execution, evaluation_time, seq_cutoff)``
adds no verdict row, no alignment row and no finding. A new evaluation time or
cutoff appends one new verdict row (history is append-only).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.alignment import derive_claim_alignment, select_latest_alignment
from hauntgraph.engine.binding import bind_execution_contract
from hauntgraph.engine.clock import VirtualClock
from hauntgraph.engine.history import VerdictHistoryWriter
from hauntgraph.engine.stage1 import ConditionEvaluation, evaluate_condition
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import ClaimAlignment, PerConditionResult, Verdict
from hauntgraph.models.evidence import (
    ClaimAlignmentRecord,
    OutcomeVerdictRecord,
    VerificationFinding,
)
from hauntgraph.store.repository import EvidenceRepository


@dataclass(frozen=True)
class EvaluationOutcome:
    """What one evaluate-and-persist call decided and what it newly wrote."""

    execution_id: str
    verdict: Verdict
    per_condition: dict[str, PerConditionResult]
    alignment: ClaimAlignment
    evaluation_time: datetime
    seq_cutoff: int
    verdict_record: OutcomeVerdictRecord
    alignment_record: ClaimAlignmentRecord
    finding_ids: list[str]
    new_verdict_row: bool
    new_alignment_row: bool
    new_finding_ids: list[str] = field(default_factory=list)
    #: The CURRENT verdict row after this call (may be older/newer than ``verdict_record``).
    #: ``alignment`` is derived from this evaluation's own verdict; ``alignment_record``
    #: and ``current_alignment`` describe the current alignment (from the current verdict).
    current_verdict_record: OutcomeVerdictRecord | None = None
    current_alignment: ClaimAlignment | None = None


def _derived_findings(
    execution_id: str,
    conditions: list[ContractCondition],
    evaluations: list[ConditionEvaluation],
) -> list[VerificationFinding]:
    """Findings that genuinely arise from the per-condition evaluations."""
    by_id = {c.id: c for c in conditions}
    out: list[VerificationFinding] = []
    for ev in evaluations:
        if ev.conflict_finding is not None:
            out.append(ev.conflict_finding)
        if ev.untrusted_evidence_finding is not None:
            out.append(ev.untrusted_evidence_finding)
        supporting = ev.supporting_observation_ids
        if ev.result in ("SATISFIED", "VIOLATION") and supporting:
            out.append(
                VerificationFinding(
                    execution_id=execution_id,
                    condition_id=ev.condition_id,
                    observation_ids=list(supporting),
                    kind="support",
                    classification="Deterministic_Finding",
                    note=(
                        f"condition {ev.condition_id} evaluated {ev.result} from "
                        f"{len(supporting)} trusted observation(s)"
                    ),
                )
            )
        elif ev.result == "INCONCLUSIVE" and supporting and ev.conflict_finding is None:
            out.append(
                VerificationFinding(
                    execution_id=execution_id,
                    condition_id=ev.condition_id,
                    observation_ids=list(supporting),
                    kind="checker_error",
                    classification="Deterministic_Finding",
                    note=(
                        f"condition {ev.condition_id} is INCONCLUSIVE: the independent "
                        "checker could not complete its read"
                    ),
                )
            )
        elif ev.result in ("PENDING", "INCONCLUSIVE") and by_id[ev.condition_id].required:
            out.append(
                VerificationFinding(
                    execution_id=execution_id,
                    condition_id=ev.condition_id,
                    observation_ids=[],
                    kind="evidence_gap",
                    classification="Unknown",
                    note=(
                        f"no admissible trusted evidence for required condition "
                        f"{ev.condition_id} (result {ev.result})"
                    ),
                )
            )
    return out


def evaluate_and_persist(
    repo: EvidenceRepository,
    clock: VirtualClock,
    execution_id: str,
    *,
    evaluation_time: datetime | None = None,
    seq_cutoff: int | None = None,
) -> EvaluationOutcome:
    """Evaluate ``execution_id`` as of ``(evaluation_time, seq_cutoff)`` and persist it.

    ``evaluation_time`` defaults to ``clock.now()`` and ``seq_cutoff`` to
    ``repo.committed_seq_cutoff()``. The observation window starts at the
    execution's stored ``start_ts``.
    """
    execution = repo.get_execution(execution_id)
    if execution is None or execution.start_ts is None:
        raise ValueError(f"execution {execution_id!r} not found or has no start_ts")
    contract = bind_execution_contract(repo.connection, execution_id)
    if seq_cutoff is None:
        seq_cutoff = repo.committed_seq_cutoff()
    if evaluation_time is None:
        evaluation_time = clock.now()

    observations = repo.list_observations(execution_id)
    status_as_of = repository_status_as_of(repo)
    evaluations = [
        evaluate_condition(
            cond,
            observations,
            evaluation_time,
            seq_cutoff,
            clock.window_expiry(execution.start_ts, cond.observation_window_ms),
            status_as_of=status_as_of,
            verifier=repo.provenance_verifier(),
            contract_version=contract.version,
        )
        for cond in contract.conditions
    ]
    aggregated = aggregate(contract.conditions, evaluations)
    per_condition = dict(aggregated.per_condition)
    findings = _derived_findings(execution_id, contract.conditions, evaluations)
    writer = VerdictHistoryWriter(repo.connection, clock)

    # Everything below is ONE write transaction (BEGIN IMMEDIATE): the writer lock is
    # taken first, so every read-compare-append is serialised against evaluators on
    # other connections, and a failure rolls the whole evaluation back.
    with repo.write_transaction():
        # Alignment is derived only AFTER the verdict, from the persisted claims.
        claims = repo.list_claims(execution_id)
        alignment = derive_claim_alignment(aggregated.verdict, claims, execution_id=execution_id)
        existing = next(
            (
                r
                for r in writer.history(execution_id)
                if r.evaluation_time == evaluation_time
                and r.seq_cutoff == seq_cutoff
                and r.verdict == aggregated.verdict
                and r.per_condition == per_condition
            ),
            None,
        )
        verdict_record = existing or writer.append_verdict(
            execution_id,
            aggregated.verdict,
            per_condition,
            evaluation_time=evaluation_time,
            seq_cutoff=seq_cutoff,
        )

        # The CURRENT alignment is a function of the CURRENT verdict (greatest
        # evaluation_time, seq_cutoff, id) read UNDER the lock, and the claims, never
        # of the evaluation that happened to run last. Append only when it differs
        # from the latest recorded one.
        current_verdict_record = writer.current(execution_id).current
        assert current_verdict_record is not None
        current_alignment = derive_claim_alignment(
            current_verdict_record.verdict, claims, execution_id=execution_id
        )
        if current_alignment.conflicting_claims_finding is not None:
            findings.append(current_alignment.conflicting_claims_finding)
        latest = select_latest_alignment(repo.list_alignments(execution_id))
        alignment_new = latest is None or latest.alignment != current_alignment.alignment
        alignment_record = (
            writer.append_alignment(execution_id, current_alignment.alignment)
            if alignment_new
            else latest
        )
        assert alignment_record is not None

        finding_ids: list[str] = []
        new_finding_ids: list[str] = []
        for finding in findings:
            already = repo.find_equivalent_finding(finding)
            stored = already or repo.insert_finding(finding)
            finding_ids.append(stored.id)
            if already is None:
                new_finding_ids.append(stored.id)

    return EvaluationOutcome(
        execution_id=execution_id,
        verdict=aggregated.verdict,
        per_condition=per_condition,
        alignment=alignment.alignment,
        evaluation_time=evaluation_time,
        seq_cutoff=seq_cutoff,
        verdict_record=verdict_record,
        alignment_record=alignment_record,
        finding_ids=finding_ids,
        new_verdict_row=existing is None,
        new_alignment_row=alignment_new,
        new_finding_ids=new_finding_ids,
        current_verdict_record=current_verdict_record,
        current_alignment=current_alignment.alignment,
    )


__all__ = ["EvaluationOutcome", "evaluate_and_persist"]
