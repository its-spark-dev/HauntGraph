"""Verdict engine Stage 1 — per-condition evaluation (Task 6.1).

This module implements the design's **Stage 1** single-direction per-condition
classification: it resolves one :class:`~hauntgraph.models.contract.ContractCondition`
to exactly one per-condition result from the closed set
``{SATISFIED, VIOLATION, PENDING, INCONCLUSIVE}``
(:data:`~hauntgraph.models.enums.PerConditionResult`).

**Evidence drives the result, not claims.** The engine iterates *Observation*
records and branches strictly on ``Observation.observation_type`` — NEVER on
``VerificationFinding.kind``, and NEVER on an ``ExecutionClaim``. An
:class:`~hauntgraph.models.evidence.ExecutionClaim` is not an input to Stage 1
at all: a claim can never establish, change, or suppress the independently
computed per-condition result. This is the "no claim ever authors a verdict"
guardrail made structural — :func:`evaluate_condition` accepts observations
only.

**The classification rules (single-direction), per the approved design:**

0. The condition's observable source is absent / unobservable → ``PENDING``
   while the window is open (``now < window_expiry``), else ``INCONCLUSIVE``.
   Absence of evidence is never an auto-``VIOLATION``.
1. Any admissible ``checker_error`` for the condition → ``INCONCLUSIVE`` (a
   checker failure is never a fabricated condition failure).
2. A ``positive`` captured at/before ``window_expiry`` → ``SATISFIED`` (terminal;
   never ``PENDING`` even with an open window). A late-captured positive
   (``capture_ts > window_expiry``) is dropped and cannot satisfy.
3. A trusted ``authoritative_negative`` with no satisfying positive →
   ``VIOLATION``. Only an authoritative negative can establish a ``VIOLATION``;
   a ``provisional_negative`` is never decisive on its own.
4. Otherwise (only provisional reads, or nothing decisive yet): ``PENDING``
   while the window is open, else ``INCONCLUSIVE``.

**As-of evaluation.** Every decision is made *as of* a specific logical
``(evaluation_time=now, seq_cutoff)``. Admissibility filtering is delegated to
Task 4.2 :func:`hauntgraph.engine.admissibility.admissible` (never reimplemented
here), which excludes future-captured (``capture_ts > now``), not-yet-ingested
(``ingestion_seq > seq_cutoff``), untrusted-timestamp, wrong-condition, and
non-active (as-of) Observations. The wall-clock ``audit_ts`` is never consulted.

**Historical as-of integrity (Task 3.3 + 4.2).** The optional ``status_as_of``
resolver (e.g. ``repository.observation_status_as_of`` via
:func:`hauntgraph.engine.admissibility.repository_status_as_of`) reconstructs an
Observation's status AS OF the cutoff from its ``superseded_at_seq`` boundary,
so superseding an Observation *later* can never change an *earlier* per-condition
evaluation.

Conflict handling (Task 6.2). When an admissible in-window positive AND an
admissible authoritative_negative are both present, they are resolved by
:func:`hauntgraph.engine.identity.is_irreconcilable` using an injectable
:data:`~hauntgraph.engine.identity.SnapshotIdentity` resolver (server-controlled
provenance by default). A same-snapshot clash yields INCONCLUSIVE and a
``conflict`` finding returned on :class:`ConditionEvaluation` (not persisted
here; the caller persists it). A pair at different snapshots is a temporal
transition and resolves per the window contract (SATISFIED).

Scope note: Task 7 (aggregation / claim alignment) is NOT implemented here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from hauntgraph.engine.admissibility import StatusAsOf, filter_admissible
from hauntgraph.engine.identity import SnapshotIdentity, default_identity, is_irreconcilable
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import PerConditionResult
from hauntgraph.models.evidence import Observation, VerificationFinding

#: A predicate deciding whether a condition's observable source is absent /
#: unobservable (design branch 0). Defaults to "never absent"; callers that
#: know a source is unobservable inject their own. Kept injectable so Stage 1
#: does not hard-code source-resolution policy (that is contract-binding, Task
#: 8.x).
AbsentSourcePredicate = Callable[[ContractCondition], bool]


def _never_absent(_cond: ContractCondition) -> bool:
    """Default :data:`AbsentSourcePredicate`: no source is treated as absent."""
    return False


@dataclass(frozen=True)
class ConditionEvaluation:
    """Structured Stage-1 result for a single condition.

    Carries the classified :attr:`result` plus the admissible Observation ids
    that drove it, so Task 7 aggregation and the UI can trace a per-condition
    result back to real evidence.
    """

    #: The condition this result is for.
    condition_id: str
    #: One of SATISFIED / VIOLATION / PENDING / INCONCLUSIVE.
    result: PerConditionResult
    #: Ids of the admissible Observations that drove the result (may be empty).
    supporting_observation_ids: list[str] = field(default_factory=list)
    #: Set (Task 6.2) when an irreconcilable same-snapshot positive/negative
    #: clash forced INCONCLUSIVE. The pure evaluation does not write to the
    #: store; the caller (Task 7 / orchestration) persists this finding via the
    #: existing ``repository.insert_finding``.
    conflict_finding: VerificationFinding | None = None


def evaluate_condition(
    condition: ContractCondition,
    observations: list[Observation],
    now: datetime,
    seq_cutoff: int,
    window_expiry: datetime,
    *,
    status_as_of: StatusAsOf | None = None,
    references_absent_source: AbsentSourcePredicate = _never_absent,
    identity: SnapshotIdentity = default_identity,
) -> ConditionEvaluation:
    """Classify one condition as of ``(now, seq_cutoff)`` (single-direction).

    Returns a :class:`ConditionEvaluation`. Claims are deliberately NOT a
    parameter: an :class:`~hauntgraph.models.evidence.ExecutionClaim` never feeds
    Stage 1. All time comparisons are logical; the wall-clock ``audit_ts`` is
    never read. Admissibility (future / not-yet-ingested / untrusted / wrong
    condition / non-active-as-of) is delegated to Task 4.2.
    """
    # Filter to admissible evidence FIRST (Task 4.2). This drops future-captured,
    # not-yet-ingested, untrusted-timestamp, wrong-condition, and (as-of) non-
    # active Observations before any decision logic runs.
    usable = filter_admissible(observations, condition, now, seq_cutoff, status_as_of=status_as_of)

    window_open = now < window_expiry

    # 0) Observable source absent / unobservable → awaiting, never VIOLATION.
    #    Absence is not failure: PENDING while open, INCONCLUSIVE after expiry.
    if references_absent_source(condition):
        return ConditionEvaluation(
            condition_id=condition.id,
            result="PENDING" if window_open else "INCONCLUSIVE",
        )

    # 1) A checker error for this condition → INCONCLUSIVE (never a fabricated
    #    failure). Decisive regardless of window state.
    checker_errors = [o for o in usable if o.observation_type == "checker_error"]
    if checker_errors:
        return ConditionEvaluation(
            condition_id=condition.id,
            result="INCONCLUSIVE",
            supporting_observation_ids=[o.id for o in checker_errors],
        )

    # Partition the remaining admissible observations by what they assert.
    # A positive only counts toward SATISFIED if captured at/before expiry: a
    # late-captured positive cannot satisfy an expired window (R3.13, R6.19).
    positives = [
        o for o in usable if o.observation_type == "positive" and o.capture_ts <= window_expiry
    ]
    authoritative_negs = [o for o in usable if o.observation_type == "authoritative_negative"]
    # provisional_negative reads are intentionally NOT decisive on their own: a
    # failure merely to observe is not a verified negative (R6.13, R6.17).

    # 2) Irreconcilable same-snapshot clash (Task 6.2): a positive and an
    #    authoritative negative about the SAME source-of-truth and SAME logical
    #    snapshot cannot both hold → INCONCLUSIVE + conflict finding. A pair at
    #    different snapshots is a temporal transition and falls through to the
    #    window contract (SATISFIED below).
    clashing_pairs = [
        (p, n)
        for p in positives
        for n in authoritative_negs
        if is_irreconcilable(p, n, condition, identity)
    ]
    if clashing_pairs:
        clash_ids: list[str] = []
        for p, n in clashing_pairs:
            for oid in (p.id, n.id):
                if oid not in clash_ids:
                    clash_ids.append(oid)
        finding = VerificationFinding(
            execution_id=clashing_pairs[0][0].execution_id,
            condition_id=condition.id,
            observation_ids=clash_ids,
            kind="conflict",
            classification="Deterministic_Finding",
            note="irreconcilable same-snapshot positive vs authoritative_negative",
        )
        return ConditionEvaluation(
            condition_id=condition.id,
            result="INCONCLUSIVE",
            supporting_observation_ids=clash_ids,
            conflict_finding=finding,
        )

    # 3) SATISFIED by an in-window positive (terminal; never PENDING even with
    #    an open window — R3.5, R3.16).
    if positives:
        return ConditionEvaluation(
            condition_id=condition.id,
            result="SATISFIED",
            supporting_observation_ids=[o.id for o in positives],
        )

    # 4) VIOLATION requires a trusted authoritative_negative (and no satisfying
    #    positive). Only an authoritative negative establishes a VIOLATION.
    if authoritative_negs:
        return ConditionEvaluation(
            condition_id=condition.id,
            result="VIOLATION",
            supporting_observation_ids=[o.id for o in authoritative_negs],
        )

    # 5) No decisive evidence (only provisional reads and/or nothing yet, or a
    #    missing/unobservable source that produced no admissible evidence):
    #    PENDING while the window is open, INCONCLUSIVE after expiry. Absence is
    #    never an auto-VIOLATION (R3.9, R6.16).
    return ConditionEvaluation(
        condition_id=condition.id,
        result="PENDING" if window_open else "INCONCLUSIVE",
    )


__all__ = [
    "AbsentSourcePredicate",
    "ConditionEvaluation",
    "evaluate_condition",
]
