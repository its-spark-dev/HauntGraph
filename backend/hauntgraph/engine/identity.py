"""Snapshot / source-of-truth identity seam and ``is_irreconcilable`` (Task 6.2).

A trusted ``positive`` and a trusted ``authoritative_negative`` are a *conflict*
only when they assert incompatible facts about the **same source-of-truth** and
the **same logical snapshot**. Observations at different logical snapshots that
reflect an allowed state transition (absent->present, present->absent) are a
*temporal change* resolved by the Observation_Window contract, never a conflict.

The identity seam
-----------------
How "same source" / "same snapshot" is decided is deliberately isolated behind
:data:`SnapshotIdentity`, a callable ``Observation -> IdentityKey | None``.
:func:`is_irreconcilable` and ``evaluate_condition`` only compare the keys it
returns; they know nothing about how a key was derived. ``None`` means "identity
cannot be established from trusted provenance" and is NEVER treated as equal to
anything, so an unidentifiable observation can neither create nor suppress a
conflict.

The default implementation, :class:`TrustedProvenanceIdentity`, derives identity
only from SERVER-CONTROLLED provenance:

* source-of-truth = ``(execution_id, condition_id, source)``, and only when
  ``source`` is one of the server-configured ``trusted_sources`` (the label the
  independent checker stamps; default ``{"independent_checker"}``). A free-text source
  label from anywhere else yields ``None``.
* snapshot = a server-stamped snapshot token when a ``snapshot_token`` provider
  supplies one, else the LOGICAL ``capture_ts`` boundary.

``Observation.payload`` (client-influenced, free text) is never read. Equal
``capture_ts`` alone is not enough for "same snapshot": the source-of-truth must
match as well, and a server-stamped token, when present, overrides the timestamp.

Strengthening in Task 6.4
-------------------------
Task 6.4 can supply a stronger ``snapshot_token`` provider (for example the
run-scoped report DB identity plus a server-stamped version token), or a whole
replacement :data:`SnapshotIdentity` callable, and pass it as the ``identity``
argument. No engine code changes: the resolver is a parameter with a safe default.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass, field

from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.evidence import Observation

#: Canonical source label stamped by the independent checker (Task 9.3). The
#: single source of truth: ``faultlab.checker`` re-exports it.
INDEPENDENT_CHECKER_SOURCE = "independent_checker"

#: Source labels trusted by default. Server configuration, not client input.
DEFAULT_TRUSTED_SOURCES: frozenset[str] = frozenset({INDEPENDENT_CHECKER_SOURCE})


@dataclass(frozen=True)
class IdentityKey:
    """Comparable identity of an observation's source-of-truth and snapshot."""

    #: Identifies the authoritative source the reading came from.
    source_of_truth: tuple[str, ...]
    #: Identifies the logical snapshot/moment the reading describes.
    snapshot: str


#: Resolver deriving an :class:`IdentityKey` from an Observation, or ``None``
#: when trusted identity cannot be established.
SnapshotIdentity = Callable[[Observation], "IdentityKey | None"]

#: Provider of a server-stamped snapshot token for an Observation (or ``None``).
SnapshotTokenProvider = Callable[[Observation], "str | None"]


@dataclass(frozen=True)
class TrustedProvenanceIdentity:
    """Default :data:`SnapshotIdentity` built from server-controlled provenance."""

    trusted_sources: Collection[str] = field(default=DEFAULT_TRUSTED_SOURCES)
    snapshot_token: SnapshotTokenProvider | None = None

    def __call__(self, observation: Observation) -> IdentityKey | None:
        if observation.source not in self.trusted_sources:
            return None
        token = self.snapshot_token(observation) if self.snapshot_token else None
        snapshot = token if token is not None else observation.capture_ts.isoformat()
        return IdentityKey(
            source_of_truth=(
                observation.execution_id,
                observation.condition_id or "",
                observation.source,
            ),
            snapshot=snapshot,
        )


#: Safe default resolver used when the caller supplies none.
default_identity: SnapshotIdentity = TrustedProvenanceIdentity()


def is_irreconcilable(
    p: Observation,
    n: Observation,
    cond: ContractCondition,
    identity: SnapshotIdentity = default_identity,
) -> bool:
    """Return True iff positive ``p`` and authoritative negative ``n`` clash.

    They clash only when both timestamps are trusted, both belong to ``cond``,
    and ``identity`` places them on the same source-of-truth AND the same
    logical snapshot. Different snapshots are a temporal transition, not a
    conflict.
    """
    if not (p.timestamp_trusted and n.timestamp_trusted):
        return False
    if p.condition_id != cond.id or n.condition_id != cond.id:
        return False
    key_p = identity(p)
    key_n = identity(n)
    if key_p is None or key_n is None:
        return False
    return key_p == key_n


__all__ = [
    "DEFAULT_TRUSTED_SOURCES",
    "INDEPENDENT_CHECKER_SOURCE",
    "IdentityKey",
    "SnapshotIdentity",
    "SnapshotTokenProvider",
    "TrustedProvenanceIdentity",
    "default_identity",
    "is_irreconcilable",
]
