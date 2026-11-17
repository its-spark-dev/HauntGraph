"""Tests for Task 8.1 submission-time structural contract validation.

These cover the engine-facing validator in
:mod:`hauntgraph.engine.contract_validation`:

* rejection of zero conditions, >100 conditions, and invalid name bounds;
* rejection of a non-measurable predicate (unsupported operator or a comparison
  operator missing its ``expected`` value), with a message identifying the
  condition;
* rejection of a missing/empty ``observable_source``;
* the valid-contract happy path persisting exactly once with stable ids;
* the store-unchanged guarantee: every rejection leaves the Evidence_Store with
  zero new ``outcome_contract``/``contract_condition`` rows.

Two layers are exercised deliberately. Some bounds (empty name, zero
conditions, empty source) are enforced by the Pydantic model at construction,
so those surface as ``pydantic.ValidationError``; the submission-level validator
re-checks the same bounds for objects hydrated *outside* the model (via
``model_construct``, which bypasses validation) and raises
``ContractValidationError``. Both rejection paths are asserted.

The store-unchanged assertions use the low-level ``schema.py``
connect/create_schema helpers plus direct SQL row counts — NOT the repository
layer — so this test owns its persistence check end to end.
"""

from __future__ import annotations

import sqlite3
from typing import get_args

import pytest
from hauntgraph.engine.contract_validation import (
    COMPARISON_OPERATORS,
    PRESENCE_OPERATORS,
    SUPPORTED_OPERATORS,
    ContractValidationError,
    persist_contract,
    validate_contract_submission,
)
from hauntgraph.models import (
    ContractCondition,
    OutcomeContract,
    Predicate,
)
from hauntgraph.models.contract import PredicateOperator
from hauntgraph.store.schema import connect_memory, create_schema
from pydantic import ValidationError


# --------------------------------------------------------------------------- #
# Fixtures / helpers
# --------------------------------------------------------------------------- #
def _condition(source: str = "reports.db:report_row") -> ContractCondition:
    """Build a valid, measurable condition (presence predicate)."""
    return ContractCondition(
        observable_source=source,
        predicate=Predicate(operator="exists", description="row persisted"),
    )


def _valid_contract() -> OutcomeContract:
    """Build a well-formed single-condition contract."""
    return OutcomeContract(
        name="persist report",
        version="1",
        conditions=[_condition()],
    )


def _row_counts(conn: sqlite3.Connection) -> tuple[int, int]:
    """Return (outcome_contract rows, contract_condition rows)."""
    contracts = conn.execute("SELECT COUNT(*) FROM outcome_contract").fetchone()[0]
    conditions = conn.execute("SELECT COUNT(*) FROM contract_condition").fetchone()[0]
    return contracts, conditions


@pytest.fixture()
def store() -> sqlite3.Connection:
    """A fresh in-memory Evidence_Store with the full schema applied."""
    conn = connect_memory()
    create_schema(conn)
    yield conn
    conn.close()


# --------------------------------------------------------------------------- #
# Vocabulary sanity: supported set matches the model's closed operators
# --------------------------------------------------------------------------- #
def test_supported_vocabulary_matches_model_operators() -> None:
    """The supported decidable vocabulary is exactly the model's operator set."""
    assert SUPPORTED_OPERATORS == set(get_args(PredicateOperator))
    assert PRESENCE_OPERATORS | COMPARISON_OPERATORS == SUPPORTED_OPERATORS
    assert PRESENCE_OPERATORS.isdisjoint(COMPARISON_OPERATORS)


# --------------------------------------------------------------------------- #
# 1. Zero conditions rejected + store unchanged
# --------------------------------------------------------------------------- #
def test_reject_empty_contract(store: sqlite3.Connection) -> None:
    """Zero conditions is rejected and leaves the Evidence_Store unchanged."""
    before = _row_counts(store)

    # (a) Model layer: Pydantic rejects an empty conditions list at construction.
    with pytest.raises(ValidationError):
        OutcomeContract(name="persist report", version="1", conditions=[])

    # (b) Submission layer: an object hydrated past the model (0 conditions) is
    #     rejected with the R1.4 message, and persist never writes.
    empty = OutcomeContract.model_construct(
        id="ctr_empty", name="persist report", version="1", conditions=[]
    )
    with pytest.raises(ContractValidationError, match="at least one Contract_Condition"):
        validate_contract_submission(empty)
    with pytest.raises(ContractValidationError, match="at least one Contract_Condition"):
        persist_contract(store, empty)

    # Store unchanged: no new contract or condition rows.
    assert _row_counts(store) == before == (0, 0)


# --------------------------------------------------------------------------- #
# 2. Excessive (>100) conditions rejected
# --------------------------------------------------------------------------- #
def test_reject_excessive_conditions(store: sqlite3.Connection) -> None:
    """More than 100 conditions is rejected at both layers; store unchanged."""
    before = _row_counts(store)

    # Model layer rejects >100 at construction.
    with pytest.raises(ValidationError):
        OutcomeContract(
            name="persist report",
            version="1",
            conditions=[_condition(f"src_{i}") for i in range(101)],
        )

    # Submission layer rejects an over-count object hydrated past the model.
    too_many = OutcomeContract.model_construct(
        id="ctr_big",
        name="persist report",
        version="1",
        conditions=[_condition(f"src_{i}") for i in range(101)],
    )
    with pytest.raises(ContractValidationError, match="at most 100"):
        validate_contract_submission(too_many)
    with pytest.raises(ContractValidationError, match="at most 100"):
        persist_contract(store, too_many)

    assert _row_counts(store) == before == (0, 0)


def test_boundary_condition_counts_accepted() -> None:
    """Exactly 1 and exactly 100 conditions both pass submission validation."""
    validate_contract_submission(_valid_contract())
    hundred = OutcomeContract(
        name="n",
        version="1",
        conditions=[_condition(f"src_{i}") for i in range(100)],
    )
    validate_contract_submission(hundred)  # does not raise


# --------------------------------------------------------------------------- #
# 3. Invalid name bounds rejected
# --------------------------------------------------------------------------- #
def test_reject_invalid_name_bounds(store: sqlite3.Connection) -> None:
    """Empty and >128-char names are rejected at both layers; store unchanged."""
    before = _row_counts(store)

    # Model layer rejects empty and over-long names at construction.
    with pytest.raises(ValidationError):
        OutcomeContract(name="", version="1", conditions=[_condition()])
    with pytest.raises(ValidationError):
        OutcomeContract(name="x" * 129, version="1", conditions=[_condition()])

    # Submission layer rejects both when hydrated past the model.
    empty_name = OutcomeContract.model_construct(
        id="ctr_en", name="", version="1", conditions=[_condition()]
    )
    long_name = OutcomeContract.model_construct(
        id="ctr_ln", name="x" * 129, version="1", conditions=[_condition()]
    )
    for bad in (empty_name, long_name):
        with pytest.raises(ContractValidationError, match="name must be"):
            validate_contract_submission(bad)
        with pytest.raises(ContractValidationError, match="name must be"):
            persist_contract(store, bad)

    assert _row_counts(store) == before == (0, 0)


def test_boundary_name_lengths_accepted() -> None:
    """Names of length 1 and 128 both pass submission validation."""
    validate_contract_submission(OutcomeContract(name="a", version="1", conditions=[_condition()]))
    validate_contract_submission(
        OutcomeContract(name="y" * 128, version="1", conditions=[_condition()])
    )


# --------------------------------------------------------------------------- #
# 4. Non-measurable predicate rejected, identifying the condition
# --------------------------------------------------------------------------- #
def test_reject_non_measurable_predicate(store: sqlite3.Connection) -> None:
    """A non-measurable predicate is rejected with a message naming the condition."""
    before = _row_counts(store)

    # (a) Unsupported operator: the model's closed vocabulary already blocks it
    #     at construction, and the submission validator blocks a hydrated one.
    with pytest.raises(ValidationError):
        Predicate(operator="looks_correct")  # type: ignore[arg-type]

    bad_op_pred = Predicate.model_construct(operator="looks_correct", expected=None)
    bad_op_cond = ContractCondition(
        observable_source="reports.db:report_row", predicate=bad_op_pred
    )
    bad_op_contract = OutcomeContract(name="persist report", version="1", conditions=[bad_op_cond])
    with pytest.raises(ContractValidationError) as exc_op:
        validate_contract_submission(bad_op_contract)
    assert "unsupported predicate operator" in exc_op.value.message
    assert bad_op_cond.id in exc_op.value.message
    assert exc_op.value.condition_id == bad_op_cond.id

    # (b) Comparison operator missing its required ``expected`` value: this is a
    #     valid object (operator is in the closed set) but structurally
    #     non-decidable, so only the submission validator can catch it.
    missing_expected = ContractCondition(
        observable_source="reports.db:report_row",
        predicate=Predicate(operator="equals", expected=None),
    )
    contract = OutcomeContract(name="persist report", version="1", conditions=[missing_expected])
    with pytest.raises(ContractValidationError) as exc_cmp:
        validate_contract_submission(contract)
    assert "non-measurable" in exc_cmp.value.message
    assert "equals" in exc_cmp.value.message
    assert missing_expected.id in exc_cmp.value.message
    assert exc_cmp.value.condition_id == missing_expected.id

    # persist must also refuse and leave the store unchanged.
    with pytest.raises(ContractValidationError):
        persist_contract(store, contract)
    assert _row_counts(store) == before == (0, 0)


def test_comparison_operator_with_expected_is_measurable() -> None:
    """A comparison operator WITH an ``expected`` value is measurable (accepted)."""
    contract = OutcomeContract(
        name="persist report",
        version="1",
        conditions=[
            ContractCondition(
                observable_source="reports.db:report_row.status",
                predicate=Predicate(operator="equals", expected="done"),
            )
        ],
    )
    validate_contract_submission(contract)  # does not raise


# --------------------------------------------------------------------------- #
# 5. Missing/empty observable_source rejected
# --------------------------------------------------------------------------- #
def test_reject_missing_observable_source(store: sqlite3.Connection) -> None:
    """Empty/whitespace observable_source is rejected at both layers."""
    before = _row_counts(store)

    # Model layer rejects an empty source (min_length=1) at construction.
    with pytest.raises(ValidationError):
        ContractCondition(observable_source="", predicate=Predicate(operator="exists"))

    # Submission layer rejects empty and whitespace-only sources hydrated past
    # the model.
    for bad_source in ("", "   "):
        cond = ContractCondition.model_construct(
            id="cnd_bad",
            observable_source=bad_source,
            predicate=Predicate(operator="exists"),
            observation_window_ms=5000,
            required=True,
        )
        contract = OutcomeContract.model_construct(
            id="ctr_ms", name="persist report", version="1", conditions=[cond]
        )
        with pytest.raises(ContractValidationError) as exc:
            validate_contract_submission(contract)
        assert "observable_source" in exc.value.message
        assert exc.value.condition_id == cond.id
        with pytest.raises(ContractValidationError):
            persist_contract(store, contract)

    assert _row_counts(store) == before == (0, 0)


# --------------------------------------------------------------------------- #
# 6. Valid contract persists exactly once with stable ids
# --------------------------------------------------------------------------- #
def test_valid_contract_persists(store: sqlite3.Connection) -> None:
    """A well-formed contract passes validation and is stored exactly once."""
    assert _row_counts(store) == (0, 0)

    contract = OutcomeContract(
        name="persist report",
        version="1",
        conditions=[
            _condition("reports.db:report_row"),
            ContractCondition(
                observable_source="reports.db:report_row.status",
                predicate=Predicate(operator="equals", expected="done"),
            ),
        ],
    )
    returned = persist_contract(store, contract)

    # Exactly one contract and its two conditions are stored.
    assert _row_counts(store) == (1, 2)

    # Stable ids: the returned contract keeps its minted ids and they match the
    # stored rows.
    assert returned.id == contract.id
    stored = store.execute("SELECT id, name, version FROM outcome_contract").fetchone()
    assert stored["id"] == contract.id
    assert stored["name"] == "persist report"
    assert stored["version"] == "1"

    stored_condition_ids = {
        row["id"]
        for row in store.execute(
            "SELECT id FROM contract_condition WHERE contract_id = ?",
            (contract.id,),
        ).fetchall()
    }
    assert stored_condition_ids == {c.id for c in contract.conditions}

    # Contracts/conditions are stored separately from observations and claims
    # (R1.6): those tables remain empty.
    assert store.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0
    assert store.execute("SELECT COUNT(*) FROM execution_claim").fetchone()[0] == 0


# --------------------------------------------------------------------------- #
# 7. Store-unchanged guarantee across a batch of invalid submissions
# --------------------------------------------------------------------------- #
def test_invalid_submissions_leave_store_unchanged(store: sqlite3.Connection) -> None:
    """Every invalid submission leaves contract/condition row counts stable."""
    before = _row_counts(store)
    assert before == (0, 0)

    invalid_contracts = [
        # zero conditions
        OutcomeContract.model_construct(id="ctr_0", name="n", version="1", conditions=[]),
        # empty name
        OutcomeContract.model_construct(
            id="ctr_1", name="", version="1", conditions=[_condition()]
        ),
        # comparison predicate missing expected
        OutcomeContract(
            name="n",
            version="1",
            conditions=[
                ContractCondition(
                    observable_source="reports.db:x",
                    predicate=Predicate(operator="greater_than", expected=None),
                )
            ],
        ),
    ]

    for bad in invalid_contracts:
        with pytest.raises(ContractValidationError):
            persist_contract(store, bad)
        # Row counts never move for a rejected submission.
        assert _row_counts(store) == before == (0, 0)
