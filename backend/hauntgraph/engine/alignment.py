"""Claim_Alignment derivation (Task 7.2) — after and independent of the verdict.

:func:`derive_claim_alignment` compares what the agent SAID (its
:class:`~hauntgraph.models.evidence.ExecutionClaim` rows) with the
ALREADY-COMPUTED Outcome_Verdict and returns a :data:`ClaimAlignment`.

**One-way dependency.** Alignment is a function of ``(verdict, claims)`` only.
This module imports neither Stage 1 nor aggregation, and neither of those
imports this module, so claim evidence can never influence a verdict. It does
not build Observations and never touches the trusted observation writer, so an
agent-reported success can never become independent evidence. It performs no
I/O: the optional ``conflicting_claims`` finding is returned unpersisted.

Alignment table (terminal claim status x verdict)::

    success + VERIFIED   -> MATCH        failure + VIOLATION -> MATCH
    success + VIOLATION  -> OVERCLAIM    failure + VERIFIED  -> UNDERCLAIM
    verdict PENDING / INCONCLUSIVE       -> NOT_ASSESSABLE (whatever the claims)

**Terminal status rule.** The distinct terminal statuses (``success`` /
``failure``) are collected from the whole claim set.

* Exactly one distinct terminal status: it is the reported status. Duplicates
  of it are harmless, and ``unknown`` / ``non_terminal`` / unrecognized claims
  alongside it are ignored (they say nothing that contradicts it).
* None (no claims, or only unknown / non_terminal / unrecognized): NOT_ASSESSABLE.
  No claim is ever synthesized.
* Both ``success`` and ``failure``: NOT_ASSESSABLE plus an unpersisted
  ``conflicting_claims`` :class:`VerificationFinding`. The finding is a fact
  about the claims, so it is produced whatever the verdict is.

The result does not depend on the order claims are supplied: claims are sorted
by id before use, and the finding note lists them in that canonical order.

**Latest alignment.** Alignment history is append-only
(``VerdictHistoryWriter.append_alignment``). :func:`select_latest_alignment`
picks the current row by greatest ``recorded_at``, then greatest row ULID.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from hauntgraph.models.enums import ClaimAlignment, Verdict
from hauntgraph.models.evidence import ClaimAlignmentRecord, ExecutionClaim, VerificationFinding

_TERMINAL = ("success", "failure")


class ClaimExecutionMismatchError(ValueError):
    """Claims passed to :func:`derive_claim_alignment` span several executions."""


@dataclass(frozen=True)
class AlignmentResult:
    """Derived alignment; nothing here has been persisted."""

    alignment: ClaimAlignment
    #: Set only when terminal claims conflict (both success and failure).
    conflicting_claims_finding: VerificationFinding | None = None


def derive_claim_alignment(
    verdict: Verdict,
    claims: Sequence[ExecutionClaim],
    *,
    execution_id: str | None = None,
) -> AlignmentResult:
    """Derive Claim_Alignment from an already-computed verdict and the claims.

    ``execution_id`` is optional; when given, every claim must belong to it,
    otherwise all claims must share one execution. A mismatch raises
    :class:`ClaimExecutionMismatchError`.
    """
    ordered = sorted(claims, key=lambda c: c.id)
    owners = {c.execution_id for c in ordered}
    if execution_id is not None:
        owners.add(execution_id)
    if len(owners) > 1:
        raise ClaimExecutionMismatchError(
            f"claims belong to different executions: {', '.join(sorted(owners))}"
        )

    terminal = [c for c in ordered if c.reported_status in _TERMINAL]
    statuses = {c.reported_status for c in terminal}

    if len(statuses) > 1:
        note = "conflicting terminal claims: " + ", ".join(
            f"{c.id}={c.reported_status}" for c in terminal
        )
        finding = VerificationFinding(
            execution_id=ordered[0].execution_id,
            condition_id=None,
            observation_ids=[],
            kind="conflicting_claims",
            classification="Deterministic_Finding",
            note=note,
        )
        return AlignmentResult("NOT_ASSESSABLE", finding)

    if not statuses or verdict not in ("VERIFIED", "VIOLATION"):
        return AlignmentResult("NOT_ASSESSABLE")

    (reported,) = statuses
    if reported == "success":
        return AlignmentResult("MATCH" if verdict == "VERIFIED" else "OVERCLAIM")
    return AlignmentResult("MATCH" if verdict == "VIOLATION" else "UNDERCLAIM")


def select_latest_alignment(
    history: Iterable[ClaimAlignmentRecord],
) -> ClaimAlignmentRecord | None:
    """Return the current alignment row: greatest ``recorded_at``, then row ULID."""
    return max(history, key=lambda r: (r.recorded_at, r.id), default=None)


__all__ = [
    "AlignmentResult",
    "ClaimExecutionMismatchError",
    "derive_claim_alignment",
    "select_latest_alignment",
]
