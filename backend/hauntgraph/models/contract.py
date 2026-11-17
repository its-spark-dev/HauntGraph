"""Outcome contract domain models (Pydantic v2).

This module implements the *model layer only* for Task 2.1: ``OutcomeContract``
and ``ContractCondition``, plus a minimal typed ``Predicate`` sufficient to
represent "names an observable source and a decidable predicate" per the
approved design's Domain Models section.

Scope note: this layer enforces structural bounds (name length, conditions
list size) via Pydantic v2 validation and mints type-prefixed ULID ids. It does
NOT implement engine validation (e.g. rejecting a *non-measurable* condition at
submit time — R1.5), storage, or the REST API; those belong to later tasks
(8.x, 3.x, 12.x).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Id prefixes and minting helpers live in the shared ``ids`` module so every
# record type mints type-prefixed ULIDs the same way. They are re-exported here
# to preserve Task 2.1's public surface (``hauntgraph.models.contract``).
from hauntgraph.models.ids import (
    CONDITION_ID_PREFIX,
    CONTRACT_ID_PREFIX,
    new_condition_id,
    new_contract_id,
)

__all__ = [
    "CONDITION_ID_PREFIX",
    "CONTRACT_ID_PREFIX",
    "ContractCondition",
    "OutcomeContract",
    "Predicate",
    "PredicateOperator",
    "new_condition_id",
    "new_contract_id",
]


#: Decidable comparison operators a predicate may assert against a source.
PredicateOperator = Literal[
    "exists",
    "not_exists",
    "equals",
    "not_equals",
    "greater_than",
    "less_than",
]


class Predicate(BaseModel):
    """A minimal, decidable predicate that yields true/false.

    This is deliberately small: it names an ``operator`` and (for comparison
    operators) an ``expected`` value. It is sufficient to represent a decidable
    postcondition without over-building a general expression language. The
    predicate is evaluated against the enclosing condition's ``observable_source``
    by the independent checker in later tasks.
    """

    model_config = ConfigDict(extra="forbid")

    operator: PredicateOperator
    #: Expected value for comparison operators. For the presence operators
    #: (``exists``/``not_exists``) this is unused and may be left ``None``.
    expected: str | int | float | bool | None = None
    #: Optional human-readable description of what is being decided.
    description: str | None = Field(default=None, max_length=512)


class ContractCondition(BaseModel):
    """A single measurable condition within an :class:`OutcomeContract`.

    Each condition names an ``observable_source`` the independent checker reads
    and a decidable ``predicate``. The observation window defaults to 5000 ms
    and conditions are ``required`` by default.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_condition_id)
    #: Names the source the checker reads (e.g. a table/row or file path).
    observable_source: str = Field(min_length=1)
    #: Decidable predicate that yields true/false against the source.
    predicate: Predicate
    #: Per-condition observation window in milliseconds (default 5s).
    observation_window_ms: int = Field(default=5000, gt=0)
    #: Whether this condition must be satisfied for the contract to verify.
    required: bool = True


class OutcomeContract(BaseModel):
    """A declared contract: a named, versioned set of measurable conditions.

    Bounds enforced at the model layer:

    * ``name`` length is 1–128 characters.
    * ``conditions`` contains between 1 and 100 :class:`ContractCondition`s.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_contract_id)
    name: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1)
    conditions: list[ContractCondition] = Field(min_length=1, max_length=100)
