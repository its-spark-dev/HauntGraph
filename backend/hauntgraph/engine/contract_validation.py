"""Submission-time structural contract validation (Task 8.1, engine-facing).

This module implements the **submission-time structural validation** the
Verification_Engine applies to an :class:`~hauntgraph.models.OutcomeContract`
*before* it is stored (R1.3, R1.4, R1.5, R1.6). It answers a single, narrow
question for every condition:

    "Does this condition name an observable source and assert a predicate that
    is structurally decidable to a Boolean true/false?"

It does **not** evaluate the contract, bind a version, or decide a verdict.

Two validation layers, deliberately kept distinct
--------------------------------------------------
* **Model layer (Task 2.1, ``models/contract.py``).** Pydantic v2 enforces the
  *constructor* bounds: ``name`` length 1-128, ``conditions`` list size 1-100,
  non-empty ``observable_source``, a closed ``PredicateOperator`` vocabulary,
  and ``extra="forbid"``. A caller that builds an ``OutcomeContract`` with
  out-of-bounds values never gets an object at all — construction raises
  ``pydantic.ValidationError``.
* **Submission layer (this module).** Given an already-constructed
  ``OutcomeContract``, re-check the same structural bounds *plus* the
  submission-only rule that a predicate must be structurally decidable, and
  surface a single, clear, submission-level message that identifies the
  offending condition. Re-checking the bounds here (rather than trusting the
  model) means the rejection message is phrased in submission terms and does
  not depend on whether a caller bypassed the model (e.g. hydrating from a dict)
  — the guarantee holds at the trust boundary regardless.

Submission-time (this task) vs runtime (Task 8.2)
-------------------------------------------------
This validator is purely **structural**. It checks that a source is *named*
(non-empty ``observable_source``) and that the predicate is *structurally
decidable*. It does **NOT** check whether the named source actually exists or
is observable in any environment — that **runtime source-availability** concern
(record an absent/unobservable source as ``Unknown``, never satisfied) belongs
to Task 8.2 (R1.9, R1.10) and is intentionally out of scope here.

Store-unchanged guarantee (R1.4, R1.5)
--------------------------------------
Validation runs strictly *before* any persistence. :func:`persist_contract`
validates first and only writes inside a single transaction on success, so an
invalid submission can never leave a partial row behind and a mid-insert
failure rolls the whole thing back. Callers that only want the check use
:func:`validate_contract_submission` and never touch the store on rejection.
"""

from __future__ import annotations

import json
import sqlite3
from typing import get_args

from hauntgraph.engine.clock import RealTimeClock, VirtualClock
from hauntgraph.models.contract import (
    ContractCondition,
    OutcomeContract,
    Predicate,
    PredicateOperator,
)

__all__ = [
    "COMPARISON_OPERATORS",
    "ContractValidationError",
    "MAX_CONDITIONS",
    "MAX_NAME_LENGTH",
    "MIN_CONDITIONS",
    "MIN_NAME_LENGTH",
    "PRESENCE_OPERATORS",
    "SUPPORTED_OPERATORS",
    "persist_contract",
    "validate_contract_submission",
]

# --- Structural bounds (mirror the Task 2.1 model layer intentionally) -------
#: Inclusive name-length bounds (R1.1).
MIN_NAME_LENGTH = 1
MAX_NAME_LENGTH = 128
#: Inclusive conditions-count bounds (R1.1): at least one, at most 100.
MIN_CONDITIONS = 1
MAX_CONDITIONS = 100

# --- The narrow, decidable predicate vocabulary ------------------------------
# The supported vocabulary is exactly the closed ``PredicateOperator`` set from
# the model layer; this module invents NO new operators. The operators split
# into two structural shapes that determine decidability:
#
#   * PRESENCE operators decide on the mere presence/absence of the named source
#     and need no ``expected`` value.
#   * COMPARISON operators decide by comparing the source against a concrete
#     ``expected`` value, so a comparison predicate with ``expected is None`` is
#     structurally NON-decidable and is rejected.
#
# Deriving the set from ``get_args(PredicateOperator)`` guarantees this stays in
# lockstep with the model's closed vocabulary: if the model adds an operator
# without classifying it here, _assert_vocabulary_complete() fails loudly.
PRESENCE_OPERATORS: frozenset[str] = frozenset({"exists", "not_exists"})
COMPARISON_OPERATORS: frozenset[str] = frozenset(
    {"equals", "not_equals", "greater_than", "less_than"}
)
#: The full supported decidable vocabulary (presence ∪ comparison).
SUPPORTED_OPERATORS: frozenset[str] = PRESENCE_OPERATORS | COMPARISON_OPERATORS


def _assert_vocabulary_complete() -> None:
    """Fail fast if the model's operator set and this classification diverge.

    This runs at import time so a future model change that adds a
    ``PredicateOperator`` member without classifying it as presence-or-comparison
    here surfaces immediately rather than silently letting an unclassified (and
    therefore unvalidated) operator through.
    """
    model_operators = set(get_args(PredicateOperator))
    if model_operators != set(SUPPORTED_OPERATORS):
        missing = model_operators - set(SUPPORTED_OPERATORS)
        extra = set(SUPPORTED_OPERATORS) - model_operators
        raise RuntimeError(
            "predicate vocabulary out of sync with PredicateOperator: "
            f"unclassified={sorted(missing)} unknown={sorted(extra)}"
        )


_assert_vocabulary_complete()


class ContractValidationError(ValueError):
    """Raised when a submitted contract fails structural validation.

    The ``message`` always identifies the problem in submission terms and, when
    the fault is a specific condition, names that condition (by its id and
    1-based position) so the rejection is actionable. It subclasses
    :class:`ValueError` so existing call sites that catch ``ValueError`` still
    work.
    """

    def __init__(self, message: str, *, condition_id: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        #: The offending condition id when the fault is condition-scoped.
        self.condition_id = condition_id


def _condition_label(index: int, condition: ContractCondition) -> str:
    """Return a human-readable label identifying a condition in messages."""
    return f"Contract_Condition #{index + 1} (id={condition.id})"


def _validate_name(name: str) -> None:
    """Reject empty or over-long contract names (R1.1)."""
    length = len(name)
    if length < MIN_NAME_LENGTH or length > MAX_NAME_LENGTH:
        raise ContractValidationError(
            f"Outcome_Contract name must be {MIN_NAME_LENGTH}-{MAX_NAME_LENGTH} "
            f"characters; got {length}."
        )


def _validate_conditions_count(conditions: list[ContractCondition]) -> None:
    """Reject zero (R1.4) or excessive (>100) conditions (R1.1)."""
    count = len(conditions)
    if count < MIN_CONDITIONS:
        # R1.4: the exact message the acceptance criterion requires.
        raise ContractValidationError("at least one Contract_Condition required")
    if count > MAX_CONDITIONS:
        raise ContractValidationError(
            f"an Outcome_Contract may declare at most {MAX_CONDITIONS} "
            f"Contract_Conditions; got {count}."
        )


def _validate_predicate(index: int, condition: ContractCondition) -> None:
    """Reject a predicate that cannot resolve to a Boolean true/false (R1.5).

    A predicate is structurally decidable when its operator is in the supported
    vocabulary AND — for a comparison operator — it carries the ``expected``
    value the comparison needs. A comparison with ``expected is None`` has no
    right-hand side and so cannot yield true/false; it is non-measurable.
    """
    predicate: Predicate = condition.predicate
    operator = predicate.operator
    label = _condition_label(index, condition)

    if operator not in SUPPORTED_OPERATORS:
        raise ContractValidationError(
            f"{label} uses unsupported predicate operator {operator!r}; "
            f"supported operators are {sorted(SUPPORTED_OPERATORS)}.",
            condition_id=condition.id,
        )

    if operator in COMPARISON_OPERATORS and predicate.expected is None:
        raise ContractValidationError(
            f"{label} is non-measurable: comparison operator {operator!r} "
            "requires an 'expected' value to yield a true/false result.",
            condition_id=condition.id,
        )


def _validate_condition(index: int, condition: ContractCondition) -> None:
    """Validate a single condition: named source + decidable predicate (R1.3)."""
    # R1.3: every condition must NAME an observable source. (The model already
    # enforces min_length=1; re-checked here so the trust boundary holds even
    # for a condition hydrated outside the model, with a submission-level msg.)
    if not condition.observable_source or not condition.observable_source.strip():
        raise ContractValidationError(
            f"{_condition_label(index, condition)} is non-measurable: it must "
            "name a non-empty observable_source.",
            condition_id=condition.id,
        )
    # R1.3/R1.5: the predicate must be structurally decidable to true/false.
    _validate_predicate(index, condition)


def validate_contract_submission(contract: OutcomeContract) -> None:
    """Validate a submitted contract structurally; raise on the first problem.

    Checks, in order:

    1. ``name`` length bounds (R1.1).
    2. ``conditions`` count bounds — reject zero (R1.4) and >100 (R1.1).
    3. For every condition: a named ``observable_source`` (R1.3) and a
       structurally decidable predicate drawn from the narrow supported
       vocabulary (R1.3, R1.5).
    4. At least one condition must be ``required=True``.

    Raises :class:`ContractValidationError` (a ``ValueError`` subclass) whose
    message identifies the problem — and, for a condition-scoped fault, the
    offending condition. Returns ``None`` on success. Performs **no** I/O and
    never touches the Evidence_Store, so a rejected submission leaves the store
    untouched by construction (R1.4, R1.5).

    NOTE: This is submission-time **structural** validation only. It does not
    check whether a named source exists or is observable at runtime — that is
    Task 8.2 (R1.9, R1.10).
    """
    _validate_name(contract.name)
    _validate_conditions_count(contract.conditions)
    for index, condition in enumerate(contract.conditions):
        _validate_condition(index, condition)
    _validate_has_required_condition(contract.conditions)


#: Message for the submission-layer "at least one required condition" rule.
NO_REQUIRED_CONDITION_MESSAGE = (
    "at least one required Contract_Condition is needed; all conditions are optional"
)


def _validate_has_required_condition(conditions: list[ContractCondition]) -> None:
    """Reject a contract whose conditions are all optional (``required=False``).

    Product decision: an all-optional contract has nothing that can verify the
    outcome, so it is not a valid submission. Mixed required + optional
    contracts remain valid. Runs after the per-condition checks so existing
    structural messages keep precedence.
    """
    if not any(c.required for c in conditions):
        raise ContractValidationError(NO_REQUIRED_CONDITION_MESSAGE)


def persist_contract(
    conn: sqlite3.Connection,
    contract: OutcomeContract,
    *,
    clock: VirtualClock | None = None,
) -> OutcomeContract:
    """Validate then persist a contract, or leave the store unchanged on failure.

    Validation runs first (:func:`validate_contract_submission`); on rejection
    this raises before any write, so the Evidence_Store is unchanged (R1.4,
    R1.5). On success the contract and its conditions are written inside a
    single transaction — a mid-insert failure rolls back the whole thing, so
    the store never holds a partially written contract. Contracts are stored in
    the ``outcome_contract``/``contract_condition`` tables, strictly separate
    from observations and claims (R1.6).

    The ``created_at`` stamp comes from the injected Virtual_Clock (default:
    wall-clock), keeping time sourcing consistent with the rest of the engine.
    Returns the (unchanged) ``contract`` with its already-minted stable ids.
    """
    # 1) Validate BEFORE touching the store (store-unchanged guarantee).
    validate_contract_submission(contract)

    created_at = (clock or RealTimeClock()).now().isoformat()

    # 2) Persist atomically under an EXPLICIT transaction.
    #
    # Preflight Correction #3: do NOT rely on ``with conn:``. Under the
    # repository's autocommit connections (``isolation_level=None``) the
    # ``with conn:`` context manager does NOT begin a transaction, so a failure
    # AFTER the parent contract insert could leave a partial contract/conditions
    # committed. Issuing an explicit ``BEGIN`` (then COMMIT/ROLLBACK) makes the
    # parent contract insert and ALL condition inserts atomic under BOTH the
    # default sqlite3 transaction mode AND ``isolation_level=None``: nothing is
    # visible until COMMIT, and any mid-insert failure ROLLBACKs the whole unit.
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "INSERT INTO outcome_contract (id, name, version, created_at) " "VALUES (?, ?, ?, ?)",
            (contract.id, contract.name, contract.version, created_at),
        )
        for condition in contract.conditions:
            conn.execute(
                "INSERT INTO contract_condition "
                "(id, contract_id, observable_source, predicate_json, "
                "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    condition.id,
                    contract.id,
                    condition.observable_source,
                    json.dumps(
                        condition.predicate.model_dump(),
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    condition.observation_window_ms,
                    1 if condition.required else 0,
                ),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return contract
