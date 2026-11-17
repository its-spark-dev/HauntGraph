"""As-of admissibility filtering (Task 4.2) — Correction #1 clock-domain.

This module implements the single as-of **admissibility** filter the
Verification_Engine applies before any per-condition decision logic runs. It
answers exactly one question for one Observation:

    "Is this Observation visible and usable for an evaluation performed at the
    logical evaluation time ``now`` and the committed ingestion boundary
    ``seq_cutoff``?"

Per the approved design (``admissible(o, cond, now, seq_cutoff)``), an
Observation is admissible iff ALL hold — every comparison in the **LOGICAL**
(Virtual_Clock) domain, the wall-clock ``audit_ts`` **never** consulted:

1. ``capture_ts <= now`` — not from the future (logical) relative to the
   evaluation.
2. ``ingestion_seq <= seq_cutoff`` — committed/visible as of the cutoff, decided
   by the monotonic **logical** ingestion marker (never ``audit_ts``).
3. ``condition_id == cond.id`` — relevant to this condition.
4. status (as-of, per Task 3.3) is ``active`` at that cutoff — a row superseded
   AT OR BEFORE the cutoff is NOT admissible; a row superseded AFTER the cutoff
   is still active as-of the earlier cutoff.
5. ``timestamp_trusted`` is True — untrusted-timestamp Observations excluded.

Scope note: this is admissibility filtering ONLY. Stage-1 verdict branching
(checker_error, positives/negatives, conflict, SATISFIED/VIOLATION/PENDING)
belongs to Task 6 and is intentionally NOT implemented here.

**As-of status and historical integrity (Task 3.3).** Supersession is recorded
as a ``superseded_at_seq`` boundary, not an in-place status overwrite, so the
status in effect AS OF a cutoff ``C`` can be reconstructed. The status filter
here uses that reconstruction (via a status resolver or the retained
``superseded_at_seq`` on the Observation) so an evaluation at an earlier cutoff
sees the row exactly as it was then.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import ObservationStatus
from hauntgraph.models.evidence import Observation

if TYPE_CHECKING:  # pragma: no cover - typing only
    from hauntgraph.store.repository import EvidenceRepository

#: A callable that returns an Observation's EFFECTIVE status as of a seq cutoff.
#: Lets the caller inject the Task 3.3 ``superseded_at_seq`` reconstruction
#: (e.g. ``repository.observation_status_as_of``) so admissibility honors
#: historical as-of integrity. When ``None``, the Observation's own ``status``
#: is used (suitable for already-as-of-filtered inputs or synthetic tests).
StatusAsOf = Callable[[Observation, int], ObservationStatus]


def admissible(
    observation: Observation,
    condition: ContractCondition,
    now: datetime,
    seq_cutoff: int,
    *,
    status_as_of: StatusAsOf | None = None,
) -> bool:
    """Return whether ``observation`` is admissible for an as-of evaluation.

    All time comparisons are in the LOGICAL (Virtual_Clock) domain. The
    wall-clock ``audit_ts`` is NEVER read here — visibility uses the monotonic
    logical ingestion marker ``ingestion_seq``, and the "not from the future"
    check uses the logical ``capture_ts`` against the logical ``now``.

    ``status_as_of``, when provided, reconstructs the status in effect at
    ``seq_cutoff`` (Task 3.3): a row superseded AT OR BEFORE the cutoff resolves
    to a non-``active`` status and is excluded, while a row superseded only
    AFTER the cutoff resolves to ``active`` and remains admissible as-of that
    earlier cutoff. Without it, the Observation's own ``status`` is used.
    """
    effective_status: ObservationStatus
    if status_as_of is not None:
        effective_status = status_as_of(observation, seq_cutoff)
    else:
        effective_status = observation.status

    return (
        observation.capture_ts <= now  # not from the future (logical)
        and observation.ingestion_seq <= seq_cutoff  # visible as of the cutoff (logical marker)
        and observation.condition_id == condition.id  # relevant to this condition
        and effective_status == "active"  # active as-of the cutoff (Task 3.3)
        and observation.timestamp_trusted  # untrusted timestamps excluded
    )


def filter_admissible(
    observations: list[Observation],
    condition: ContractCondition,
    now: datetime,
    seq_cutoff: int,
    *,
    status_as_of: StatusAsOf | None = None,
) -> list[Observation]:
    """Return the subset of ``observations`` admissible at ``(now, seq_cutoff)``.

    A thin convenience over :func:`admissible`; preserves input order.
    """
    return [
        o
        for o in observations
        if admissible(o, condition, now, seq_cutoff, status_as_of=status_as_of)
    ]


def committed_seq_cutoff(repository: EvidenceRepository) -> int:
    """Compute a committed ``seq_cutoff`` from the repository.

    Returns the highest COMMITTED ingestion sequence number allocated (rows and
    supersession boundaries share one counter). Consistent with Preflight
    Correction #1: each seq is allocated atomically with its row or supersession
    update, so every seq ``<= cutoff`` is backed by a committed change and an
    as-of query at this cutoff never sees a committed hole.
    """
    return repository.committed_seq_cutoff()


def repository_status_as_of(repository: EvidenceRepository) -> StatusAsOf:
    """Build a :data:`StatusAsOf` bound to ``repository`` (Task 3.3 resolver).

    The returned callable reconstructs an Observation's effective status as of a
    given ``seq_cutoff`` from the retained ``superseded_at_seq`` marker.
    """

    def _resolve(observation: Observation, seq_cutoff: int) -> ObservationStatus:
        return repository.observation_status_as_of(observation.id, seq_cutoff)

    return _resolve


__all__ = [
    "StatusAsOf",
    "admissible",
    "committed_seq_cutoff",
    "filter_admissible",
    "repository_status_as_of",
]
