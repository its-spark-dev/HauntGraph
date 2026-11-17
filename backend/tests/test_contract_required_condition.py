"""Submission rule: a contract needs at least one required Contract_Condition."""

from __future__ import annotations

import sqlite3

import pytest
from hauntgraph.engine.contract_validation import (
    ContractValidationError,
    persist_contract,
    validate_contract_submission,
)
from hauntgraph.models import ContractCondition, OutcomeContract, Predicate
from hauntgraph.store.schema import connect_memory, create_schema

MESSAGE = "at least one required Contract_Condition is needed; all conditions are optional"
MODES = pytest.mark.parametrize(
    "isolation_level", ["", None], ids=["default-mode", "autocommit-None"]
)


def _cond(required: bool, source: str = "report_db.rows") -> ContractCondition:
    return ContractCondition(
        observable_source=source, predicate=Predicate(operator="exists"), required=required
    )


def _contract(*flags: bool, name: str = "persist report") -> OutcomeContract:
    return OutcomeContract(name=name, version="1", conditions=[_cond(f) for f in flags])


def _counts(conn: sqlite3.Connection) -> tuple[int, int]:
    return (
        conn.execute("SELECT COUNT(*) FROM outcome_contract").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM contract_condition").fetchone()[0],
    )


def _store(isolation_level) -> sqlite3.Connection:
    conn = connect_memory()
    conn.isolation_level = isolation_level
    create_schema(conn)
    return conn


@pytest.mark.parametrize("flags", [(False,), (False, False, False)])
def test_all_optional_rejected(flags) -> None:
    with pytest.raises(ContractValidationError) as exc:
        validate_contract_submission(_contract(*flags))
    assert exc.value.message == MESSAGE


@pytest.mark.parametrize("flags", [(True,), (True, True), (False, True), (True, False, False)])
def test_with_required_condition_accepted(flags) -> None:
    validate_contract_submission(_contract(*flags))


def test_zero_conditions_keeps_r14_message() -> None:
    contract = OutcomeContract.model_construct(id="ctr_z", name="n", version="1", conditions=[])
    with pytest.raises(ContractValidationError) as exc:
        validate_contract_submission(contract)
    assert exc.value.message == "at least one Contract_Condition required"


def test_existing_bounds_still_rejected() -> None:
    too_many = OutcomeContract.model_construct(
        id="ctr_m", name="n", version="1", conditions=[_cond(True) for _ in range(101)]
    )
    with pytest.raises(ContractValidationError, match="at most 100"):
        validate_contract_submission(too_many)

    bad_name = OutcomeContract.model_construct(
        id="ctr_n", name="x" * 129, version="1", conditions=[_cond(True)]
    )
    with pytest.raises(ContractValidationError, match="name must be"):
        validate_contract_submission(bad_name)

    non_measurable = ContractCondition(
        observable_source="s", predicate=Predicate(operator="equals"), required=True
    )
    contract = OutcomeContract.model_construct(
        id="ctr_p", name="n", version="1", conditions=[non_measurable]
    )
    with pytest.raises(ContractValidationError, match="non-measurable"):
        validate_contract_submission(contract)


@MODES
@pytest.mark.parametrize("flags", [(False,), (False, False)])
def test_rejected_all_optional_leaves_store_unchanged(isolation_level, flags) -> None:
    conn = _store(isolation_level)
    with pytest.raises(ContractValidationError) as exc:
        persist_contract(conn, _contract(*flags))
    assert exc.value.message == MESSAGE
    assert _counts(conn) == (0, 0)
    assert not conn.in_transaction
    conn.close()


@MODES
def test_mixed_contract_persisted_exactly_once(isolation_level) -> None:
    conn = _store(isolation_level)
    persist_contract(conn, _contract(True, False))
    assert _counts(conn) == (1, 2)
    flags = sorted(r[0] for r in conn.execute("SELECT required FROM contract_condition"))
    assert flags == [0, 1]
    conn.close()


@MODES
def test_rejection_then_valid_submission_has_no_partial_state(isolation_level) -> None:
    conn = _store(isolation_level)
    with pytest.raises(ContractValidationError):
        persist_contract(conn, _contract(False, False))
    persist_contract(conn, _contract(True))
    assert _counts(conn) == (1, 1)
    conn.close()
