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

Trusted terminal evidence (Preflight 1, "Option A"). ``observation_type`` alone
is client-controllable through the generic insert path, so it is NOT sufficient
to establish a terminal outcome. Both terminal types, ``positive`` (SATISFIED)
and ``authoritative_negative`` (VIOLATION), count ONLY if all hold:

* (i) the Observation's server-issued provenance VERIFIES via the repository's
  existing :class:`~hauntgraph.store.repository.ProvenanceVerifier` (the
  ``verifier`` parameter; HMAC under the server key, which covers
  ``observation_type``, ``timestamp_trusted`` and the condition binding);
* (ii) its ``producer_id`` is in the authorized-producer set
  (``trusted_producers``, default
  :data:`~hauntgraph.engine.identity.DEFAULT_TRUSTED_PRODUCERS`; explicit and
  extensible, never derived from client input);
* (iii) its verified ``condition_binding`` equals
  :func:`~hauntgraph.engine.identity.condition_binding_digest` of the condition
  being evaluated and the supplied ``contract_version``, so evidence about a
  different predicate or contract version can neither satisfy nor violate it.

This fails closed: with no ``verifier`` or no ``contract_version`` no terminal
evidence is trusted. Untrusted terminal evidence is never deleted or mutated;
it is excluded from the decision and conflict detection and reported on
:attr:`ConditionEvaluation.excluded_untrusted_observation_ids` (plus an
``evidence_gap`` finding, returned and not persisted here). ``checker_error``
and ``provisional_negative`` need no provenance: they can only move a result
toward INCONCLUSIVE/PENDING, never establish SATISFIED or VIOLATION.

Scope note: Task 7 (aggregation / claim alignment) is NOT implemented here.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import datetime

from hauntgraph.engine.admissibility import StatusAsOf, filter_admissible
from hauntgraph.engine.identity import (
    DEFAULT_TRUSTED_PRODUCERS,
    ProvenanceChecker,
    SnapshotIdentity,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    default_identity,
    is_irreconcilable,
)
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
    #: Ids of admissible ``positive`` / ``authoritative_negative`` Observations
    #: that were NOT trusted (provenance did not verify, producer not
    #: authorized, or binding did not match this condition/contract version) and
    #: were therefore excluded from the decision. They remain stored untouched.
    excluded_untrusted_observation_ids: list[str] = field(default_factory=list)
    #: Set when untrusted terminal evidence was excluded. An ``evidence_gap``
    #: finding references ZERO observations (R5.2); the ids are in
    #: :attr:`excluded_untrusted_observation_ids` and the note. Not persisted
    #: here; the caller persists it.
    untrusted_evidence_finding: VerificationFinding | None = None


def _is_trusted_terminal(
    obs: Observation,
    *,
    expected_binding: str | None,
    verifier: ProvenanceChecker | None,
    trusted_producers: Collection[str],
) -> bool:
    """True iff ``obs`` may establish SATISFIED/VIOLATION. Fail-closed."""
    if verifier is None or expected_binding is None:
        return False
    if obs.producer_id is None or obs.producer_id not in trusted_producers:
        return False
    if not verifier.verify(obs):
        return False
    # condition_binding is covered by the MAC, so after verify() it is the
    # server-issued value, not a client claim.
    return obs.condition_binding == expected_binding


def evaluate_condition(
    condition: ContractCondition,
    observations: list[Observation],
    now: datetime,
    seq_cutoff: int,
    window_expiry: datetime,
    *,
    status_as_of: StatusAsOf | None = None,
    references_absent_source: AbsentSourcePredicate = _never_absent,
    identity: SnapshotIdentity | None = None,
    verifier: ProvenanceChecker | None = None,
    contract_version: str | None = None,
    trusted_producers: Collection[str] = DEFAULT_TRUSTED_PRODUCERS,
) -> ConditionEvaluation:
    """Classify one condition as of ``(now, seq_cutoff)`` (single-direction).

    Returns a :class:`ConditionEvaluation`. Claims are deliberately NOT a
    parameter: an :class:`~hauntgraph.models.evidence.ExecutionClaim` never feeds
    Stage 1. All time comparisons are logical; the wall-clock ``audit_ts`` is
    never read. Admissibility (future / not-yet-ingested / untrusted / wrong
    condition / non-active-as-of) is delegated to Task 4.2.

    Trust parameters (keyword-only, all fail-closed):

    ``verifier``
        Provenance verifier, normally ``repo.provenance_verifier()``. Without
        it NO ``positive`` / ``authoritative_negative`` is trusted, so neither
        SATISFIED nor VIOLATION can be established.
    ``contract_version``
        The contract version this condition is evaluated under. Terminal
        evidence must carry the binding digest of ``(condition,
        contract_version)``; without a version, binding cannot be checked and
        no terminal evidence is trusted.
    ``trusted_producers``
        Authorized ``producer_id`` set (server configuration, never client
        input). Extend it to admit another verified producer.
    ``identity``
        Same-snapshot resolver for conflict detection. If ``None`` (default)
        it is derived as ``TrustedProvenanceIdentity(verifier,
        trusted_producers)`` when a verifier is supplied, else fail-closed
        ``default_identity``. An explicit resolver is used as given.
    """
    if identity is None:
        identity = (
            TrustedProvenanceIdentity(verifier, trusted_producers)
            if verifier is not None
            else default_identity
        )
    expected_binding = (
        condition_binding_digest(condition, contract_version)
        if contract_version is not None
        else None
    )
    # Filter to admissible evidence FIRST (Task 4.2). This drops future-captured,
    # not-yet-ingested, untrusted-timestamp, wrong-condition, and (as-of) non-
    # active Observations before any decision logic runs.
    usable = filter_admissible(observations, condition, now, seq_cutoff, status_as_of=status_as_of)

    # Split terminal evidence into trusted / untrusted BEFORE any decision.
    # Untrusted terminal evidence is preserved and reported, never decisive.
    excluded: list[Observation] = []
    trusted_usable: list[Observation] = []
    for o in usable:
        if o.observation_type in ("positive", "authoritative_negative") and not (
            _is_trusted_terminal(
                o,
                expected_binding=expected_binding,
                verifier=verifier,
                trusted_producers=trusted_producers,
            )
        ):
            excluded.append(o)
        else:
            trusted_usable.append(o)
    usable = trusted_usable
    excluded_ids = [o.id for o in excluded]
    untrusted_finding = (
        VerificationFinding(
            execution_id=excluded[0].execution_id,
            condition_id=condition.id,
            observation_ids=[],
            kind="evidence_gap",
            classification="Deterministic_Finding",
            note=(
                "terminal evidence excluded: provenance/producer/binding not trusted "
                f"(observation ids: {', '.join(excluded_ids)})"
            ),
        )
        if excluded
        else None
    )

    def _result(
        result: PerConditionResult,
        supporting: list[str] | None = None,
        conflict: VerificationFinding | None = None,
    ) -> ConditionEvaluation:
        return ConditionEvaluation(
            condition_id=condition.id,
            result=result,
            supporting_observation_ids=supporting or [],
            conflict_finding=conflict,
            excluded_untrusted_observation_ids=list(excluded_ids),
            untrusted_evidence_finding=untrusted_finding,
        )

    window_open = now < window_expiry

    # 0) Observable source absent / unobservable → awaiting, never VIOLATION.
    #    Absence is not failure: PENDING while open, INCONCLUSIVE after expiry.
    if references_absent_source(condition):
        return _result("PENDING" if window_open else "INCONCLUSIVE")

    # 1) A checker error for this condition → INCONCLUSIVE (never a fabricated
    #    failure). Decisive regardless of window state. NO provenance is needed:
    #    a checker_error can only push toward INCONCLUSIVE (the fail-safe
    #    direction), so forging one can at worst withhold a verdict, never
    #    fabricate SATISFIED or VIOLATION.
    checker_errors = [o for o in usable if o.observation_type == "checker_error"]
    if checker_errors:
        return _result("INCONCLUSIVE", [o.id for o in checker_errors])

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
        return _result("INCONCLUSIVE", clash_ids, finding)

    # 3) SATISFIED by an in-window positive (terminal; never PENDING even with
    #    an open window — R3.5, R3.16).
    if positives:
        return _result("SATISFIED", [o.id for o in positives])

    # 4) VIOLATION requires a trusted authoritative_negative (and no satisfying
    #    positive). Only an authoritative negative establishes a VIOLATION.
    if authoritative_negs:
        return _result("VIOLATION", [o.id for o in authoritative_negs])

    # 5) No decisive evidence (only provisional reads and/or nothing yet, or a
    #    missing/unobservable source that produced no admissible evidence):
    #    PENDING while the window is open, INCONCLUSIVE after expiry. Absence is
    #    never an auto-VIOLATION (R3.9, R6.16).
    return _result("PENDING" if window_open else "INCONCLUSIVE")


__all__ = [
    "AbsentSourcePredicate",
    "ConditionEvaluation",
    "evaluate_condition",
]
