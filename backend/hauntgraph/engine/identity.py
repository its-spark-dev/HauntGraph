"""Snapshot / source-of-truth identity seam and ``is_irreconcilable`` (Tasks 6.2, 6.4).

A trusted ``positive`` and a trusted ``authoritative_negative`` are a *conflict*
only when they assert incompatible facts about the **same source-of-truth** and
the **same logical snapshot**. Observations at different snapshots that reflect
an allowed state transition (absent->present, present->absent) are a *temporal
change* resolved by the Observation_Window contract, never a conflict.

The identity seam
-----------------
How "same source" / "same snapshot" is decided is isolated behind
:data:`SnapshotIdentity`, a callable ``Observation -> IdentityKey | None``.
``None`` means "identity cannot be established from verified provenance" and is
NEVER equal to anything, so an unidentifiable observation can neither create nor
suppress a conflict.

Server-controlled identity (Task 6.4)
-------------------------------------
:class:`TrustedProvenanceIdentity` derives identity ONLY from a provenance tag
that a repository-held verifier validates (HMAC under a server key; see
:mod:`hauntgraph.store.repository`). The tag is written solely by the
independent checker's trusted path, and the checker computes ``snapshot_id``
from the committed state it actually read. The resolver never reads
``observation.source`` for authority, never reads ``payload``, and never uses
``capture_ts``. Missing, partial, forged or tampered tags yield ``None``.

``default_identity`` is fail-closed (always ``None``) because no verifier exists
without a store. Callers wanting conflict detection pass
``TrustedProvenanceIdentity(repo.provenance_verifier())``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Protocol

from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.evidence import Observation

#: Canonical label of the independent checker. Single shared constant: it is the
#: checker's (informational) ``source`` label AND the ``producer_id`` value the
#: trusted write path stamps. ``faultlab.checker`` re-exports it.
INDEPENDENT_CHECKER_SOURCE = "independent_checker"

#: Producer id and ``source`` label of the local user-artifact checker (Task 14.2).
LOCAL_ARTIFACT_CHECKER_PRODUCER = "local_artifact_checker"
LOCAL_ARTIFACT_CHECKER_SOURCE = LOCAL_ARTIFACT_CHECKER_PRODUCER

#: The ENUMERATED producers the repository's trusted writer can stamp. Server
#: configuration, never input: an unknown producer string cannot be written.
KNOWN_PRODUCERS: frozenset[str] = frozenset(
    {INDEPENDENT_CHECKER_SOURCE, LOCAL_ARTIFACT_CHECKER_PRODUCER}
)

#: Producers whose verified tags are accepted. Server configuration, not input.
DEFAULT_TRUSTED_PRODUCERS: frozenset[str] = KNOWN_PRODUCERS


_BINDING_VERSION = "hg-binding-v1"


def condition_binding_digest(condition: ContractCondition, contract_version: str) -> str:
    """Deterministic sha256 hex naming ONE proposition (Preflight 2).

    Digests a versioned JSON array (positional, so independent of any dict
    ordering) of: condition id, contract version, observable source, predicate
    operator, predicate expected. ``description`` is deliberately excluded
    (display text). Changing any digested field changes the digest, so two
    observations with different bindings answer different questions.
    """
    canonical = json.dumps(
        [
            _BINDING_VERSION,
            condition.id,
            contract_version,
            condition.observable_source,
            condition.predicate.operator,
            condition.predicate.expected,
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


class ProvenanceChecker(Protocol):
    """Anything that can verify an Observation's server-issued provenance tag."""

    def verify(self, observation: Observation) -> bool: ...


@dataclass(frozen=True)
class IdentityKey:
    """Comparable identity of an observation's source-of-truth and snapshot."""

    #: (execution_id, condition_id, source_of_truth_id from the verified tag).
    source_of_truth: tuple[str, ...]
    #: The verified, server-computed snapshot id.
    snapshot: str
    #: The verified condition binding (the proposition evaluated). Different
    #: bindings are different propositions and never the same identity.
    binding: str


#: Resolver deriving an :class:`IdentityKey` from an Observation, or ``None``
#: when trusted identity cannot be established.
SnapshotIdentity = Callable[[Observation], "IdentityKey | None"]


def _no_identity(_observation: Observation) -> IdentityKey | None:
    """Fail-closed resolver: no verifier available, so no identity."""
    return None


@dataclass(frozen=True)
class TrustedProvenanceIdentity:
    """:data:`SnapshotIdentity` built only from verified server-issued provenance."""

    verifier: ProvenanceChecker
    trusted_producers: Collection[str] = field(default=DEFAULT_TRUSTED_PRODUCERS)

    def __call__(self, observation: Observation) -> IdentityKey | None:
        producer_id = observation.producer_id
        source_of_truth_id = observation.source_of_truth_id
        snapshot_id = observation.snapshot_id
        binding = observation.condition_binding
        if not (producer_id and source_of_truth_id and snapshot_id and binding):
            return None
        if producer_id not in self.trusted_producers:
            return None
        if not self.verifier.verify(observation):
            return None
        return IdentityKey(
            source_of_truth=(
                observation.execution_id,
                observation.condition_id or "",
                source_of_truth_id,
            ),
            snapshot=snapshot_id,
            binding=binding,
        )


#: Safe default resolver used when the caller supplies none (fail-closed).
default_identity: SnapshotIdentity = _no_identity


def is_irreconcilable(
    p: Observation,
    n: Observation,
    cond: ContractCondition,
    identity: SnapshotIdentity = default_identity,
) -> bool:
    """Return True iff positive ``p`` and authoritative negative ``n`` clash.

    They clash only when both timestamps are trusted, both belong to ``cond``,
    and ``identity`` places them on the same source-of-truth AND the same
    logical snapshot AND the same condition binding (the same proposition).
    Different snapshots are a temporal transition, not a conflict; different
    bindings are different questions, not a contradiction.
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
    "DEFAULT_TRUSTED_PRODUCERS",
    "INDEPENDENT_CHECKER_SOURCE",
    "KNOWN_PRODUCERS",
    "LOCAL_ARTIFACT_CHECKER_PRODUCER",
    "LOCAL_ARTIFACT_CHECKER_SOURCE",
    "IdentityKey",
    "ProvenanceChecker",
    "SnapshotIdentity",
    "TrustedProvenanceIdentity",
    "condition_binding_digest",
    "default_identity",
    "is_irreconcilable",
]
