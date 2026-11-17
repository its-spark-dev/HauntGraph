"""Domain models (Pydantic v2).

Contract and condition models land in Task 2.1. Evidence and verdict models
are implemented in later tasks (2.2+).
"""

from __future__ import annotations

from hauntgraph.models.contract import (
    CONDITION_ID_PREFIX,
    CONTRACT_ID_PREFIX,
    ContractCondition,
    OutcomeContract,
    Predicate,
    PredicateOperator,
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
