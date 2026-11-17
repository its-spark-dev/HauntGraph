"""Exactly-one-version binding and unobservable-source handling (Task 8.2).

Two narrow engine-facing concerns, both read-only against the Evidence_Store:

1. **Exactly-one contract version.** An execution is evaluated against exactly
   the contract version recorded on the execution row (the version in effect
   when it ran). :func:`bind_execution_contract` rejects zero bound versions and
   ambiguous (multiple) requested versions with a clear error. It never picks
   the newest version, and never writes: the rejection path performs only
   ``SELECT`` statements, so stored execution evidence cannot be mutated.

2. **Unknown / unobservable sources.** :func:`make_absent_source_resolver`
   builds the predicate injected into
   :func:`hauntgraph.engine.stage1.evaluate_condition` as
   ``references_absent_source``. A condition whose ``observable_source`` is not
   known/available for the bound environment is thereby evaluated as Unknown:
   PENDING while the window is open, INCONCLUSIVE after expiry, never
   SATISFIED or VIOLATION.

This is deliberately not a source-integration framework: the availability set is
supplied by the caller (the server-side environment description).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection, Sequence

from hauntgraph.engine.stage1 import AbsentSourcePredicate
from hauntgraph.models.contract import (
    ContractCondition,
    OutcomeContract,
    Predicate,
)


class VersionBindingError(ValueError):
    """Base class for contract-version binding rejections."""


class NoBoundVersionError(VersionBindingError):
    """Zero (or inconsistent) contract versions are bound to the execution."""


class AmbiguousVersionBindingError(VersionBindingError):
    """More than one contract version was requested for the execution."""


def bind_execution_contract(
    conn: sqlite3.Connection,
    execution_id: str,
    *,
    requested_versions: Sequence[str] | None = None,
) -> OutcomeContract:
    """Resolve the single contract version bound to ``execution_id``.

    The execution's recorded ``contract_version`` is authoritative. If
    ``requested_versions`` is given it must contain exactly one distinct value
    equal to that recorded version: none is rejected as unbound, several as
    ambiguous, and a different single value as a mismatch. Newer versions are
    never substituted. Raises :class:`VersionBindingError` subclasses; performs
    no writes.
    """
    row = conn.execute(
        "SELECT contract_id, contract_version FROM execution WHERE id = ?", (execution_id,)
    ).fetchone()
    if row is None:
        raise NoBoundVersionError(f"execution {execution_id!r} not found; no contract bound")
    contract_id, bound_version = row[0], row[1]

    if requested_versions is not None:
        distinct = set(requested_versions)
        if not distinct:
            raise NoBoundVersionError(
                f"no contract version requested for execution {execution_id!r}"
            )
        if len(distinct) > 1:
            raise AmbiguousVersionBindingError(
                f"ambiguous contract version selection for execution {execution_id!r}: "
                f"{sorted(distinct)}; exactly one version must be bound"
            )
        (requested,) = distinct
        if requested != bound_version:
            raise NoBoundVersionError(
                f"requested version {requested!r} does not match the version "
                f"{bound_version!r} recorded for execution {execution_id!r}"
            )

    contract_row = conn.execute(
        "SELECT id, name, version FROM outcome_contract WHERE id = ?", (contract_id,)
    ).fetchone()
    if contract_row is None or contract_row[2] != bound_version:
        raise NoBoundVersionError(
            f"contract {contract_id!r} version {bound_version!r} is not stored; "
            f"execution {execution_id!r} has no bound contract version"
        )

    condition_rows = conn.execute(
        "SELECT id, observable_source, predicate_json, observation_window_ms, required "
        "FROM contract_condition WHERE contract_id = ? ORDER BY rowid",
        (contract_id,),
    ).fetchall()
    conditions = [
        ContractCondition(
            id=r[0],
            observable_source=r[1],
            predicate=Predicate(**json.loads(r[2])),
            observation_window_ms=r[3],
            required=bool(r[4]),
        )
        for r in condition_rows
    ]
    if not conditions:
        raise NoBoundVersionError(f"contract {contract_id!r} has no conditions to bind")
    return OutcomeContract(
        id=contract_row[0], name=contract_row[1], version=contract_row[2], conditions=conditions
    )


def make_absent_source_resolver(
    known_sources: Collection[str],
    unavailable_sources: Collection[str] = (),
) -> AbsentSourcePredicate:
    """Build the ``references_absent_source`` predicate for Stage 1.

    Returns True (source is Unknown/unobservable) when the condition's
    ``observable_source`` is not in ``known_sources`` or is explicitly listed in
    ``unavailable_sources``.
    """
    known = frozenset(known_sources)
    unavailable = frozenset(unavailable_sources)

    def _references_absent_source(condition: ContractCondition) -> bool:
        source = condition.observable_source
        return source not in known or source in unavailable

    return _references_absent_source


__all__ = [
    "AmbiguousVersionBindingError",
    "NoBoundVersionError",
    "VersionBindingError",
    "bind_execution_contract",
    "make_absent_source_resolver",
]
