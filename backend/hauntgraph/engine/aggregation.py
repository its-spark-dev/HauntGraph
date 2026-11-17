"""Verdict engine Stage 2 — overall aggregation (Task 7.1).

:func:`aggregate` folds the per-condition results produced by Stage 1
(:func:`hauntgraph.engine.stage1.evaluate_condition`) into exactly one
Outcome_Verdict using the precedence::

    VIOLATION > INCONCLUSIVE > PENDING > VERIFIED

Only **required** conditions take part. A satisfied condition is never pending,
so when every required condition is ``SATISFIED`` the verdict is ``VERIFIED``
even if an observation window is still open.

**Trust boundary.** ``aggregate`` consumes :class:`ConditionEvaluation` objects
and treats them as plain data. Provenance, producer and condition-binding checks
(and the exclusion of untrusted terminal evidence) are Stage 1's job; they are
deliberately NOT repeated here, and there is no second trust system. By
contract the caller passes only Stage 1 output. A hand-built evaluation is just
data and is aggregated as given.

**Claims never matter.** The function has no claim parameter and this module
does not import any claim or alignment type. Claim_Alignment (Task 7.2) is
derived afterwards from the verdict.

**Optional conditions** (``required=False``) never influence the verdict, in
either direction. Their per-condition results are still reported in
:attr:`AggregateResult.per_condition`.

**Decision for the product owner: a contract with NO required conditions.**
Contract validation (Task 8.1) rejects zero conditions but does not forbid an
all-optional contract. Returning ``VERIFIED`` there would be a vacuous pass, so
this function fails closed and returns ``INCONCLUSIVE``.

**Input integrity.** Every required condition needs exactly one evaluation,
matched by ``condition_id``. A missing evaluation for a required condition, a
duplicate evaluation, an evaluation for an unknown condition id, a duplicate
condition id, or an empty condition list raises :class:`AggregationInputError`.
Nothing is silently skipped or treated as satisfied.

The function is pure: it does not touch the store. The findings carried on the
evaluations are surfaced on the result so a later task can persist them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from hauntgraph.engine.stage1 import ConditionEvaluation
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import PerConditionResult, Verdict
from hauntgraph.models.evidence import VerificationFinding


class AggregationInputError(ValueError):
    """The conditions/evaluations passed to :func:`aggregate` are inconsistent."""


@dataclass(frozen=True)
class AggregateResult:
    """Outcome of Stage 2 aggregation (nothing here has been persisted)."""

    #: The overall Outcome_Verdict.
    verdict: Verdict
    #: condition_id -> per-condition result, for every evaluated condition
    #: (required and optional). Matches ``OutcomeVerdictRecord.per_condition``.
    per_condition: Mapping[str, PerConditionResult]
    #: ``conflict`` findings carried from the evaluations, in condition order.
    conflict_findings: tuple[VerificationFinding, ...] = field(default_factory=tuple)
    #: ``evidence_gap`` findings for excluded untrusted terminal evidence.
    untrusted_evidence_findings: tuple[VerificationFinding, ...] = field(default_factory=tuple)


def aggregate(
    conditions: Sequence[ContractCondition],
    evaluations: Sequence[ConditionEvaluation],
) -> AggregateResult:
    """Aggregate Stage 1 evaluations into one Outcome_Verdict.

    See the module docstring for precedence, optional-condition handling, the
    no-required-conditions decision and the input-integrity errors.
    """
    if not conditions:
        raise AggregationInputError("at least one condition is required")

    by_id: dict[str, ContractCondition] = {}
    for cond in conditions:
        if cond.id in by_id:
            raise AggregationInputError(f"duplicate condition id: {cond.id}")
        by_id[cond.id] = cond

    evaluated: dict[str, ConditionEvaluation] = {}
    for ev in evaluations:
        if ev.condition_id not in by_id:
            raise AggregationInputError(f"evaluation for unknown condition id: {ev.condition_id}")
        if ev.condition_id in evaluated:
            raise AggregationInputError(f"duplicate evaluation for condition id: {ev.condition_id}")
        evaluated[ev.condition_id] = ev

    missing = [c.id for c in conditions if c.required and c.id not in evaluated]
    if missing:
        raise AggregationInputError(
            f"missing evaluation for required condition(s): {', '.join(missing)}"
        )

    required_results = [evaluated[c.id].result for c in conditions if c.required]
    verdict: Verdict
    if not required_results:
        verdict = "INCONCLUSIVE"  # fail closed: never a vacuous VERIFIED
    elif "VIOLATION" in required_results:
        verdict = "VIOLATION"
    elif "INCONCLUSIVE" in required_results:
        verdict = "INCONCLUSIVE"
    elif "PENDING" in required_results:
        verdict = "PENDING"
    else:
        verdict = "VERIFIED"

    ordered = [evaluated[c.id] for c in conditions if c.id in evaluated]
    return AggregateResult(
        verdict=verdict,
        per_condition={ev.condition_id: ev.result for ev in ordered},
        conflict_findings=tuple(ev.conflict_finding for ev in ordered if ev.conflict_finding),
        untrusted_evidence_findings=tuple(
            ev.untrusted_evidence_finding for ev in ordered if ev.untrusted_evidence_finding
        ),
    )


__all__ = ["AggregateResult", "AggregationInputError", "aggregate"]
