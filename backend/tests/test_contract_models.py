"""Tests for the Task 2.1 contract/condition model layer.

These exercise the Pydantic v2 bounds validation and the type-prefixed ULID id
generation for ``OutcomeContract`` and ``ContractCondition``. This is the model
layer only — engine-level checks (e.g. non-measurable condition rejection at
submit time, R1.5) are covered by later tasks.
"""

from __future__ import annotations

import pytest
from hauntgraph.models import (
    CONDITION_ID_PREFIX,
    CONTRACT_ID_PREFIX,
    ContractCondition,
    OutcomeContract,
    Predicate,
)
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError


def _condition(source: str = "reports.db:report_row") -> ContractCondition:
    """Build a valid condition for use in contract fixtures."""
    return ContractCondition(
        observable_source=source,
        predicate=Predicate(operator="exists", description="row persisted"),
    )


def test_contract_models_validate_bounds() -> None:
    """The model layer rejects out-of-bounds contracts and accepts valid ones.

    Covers the Task 2.1 completion check: reject (a) zero conditions,
    (b) >100 conditions, (c) empty name, (d) name longer than 128; accept a
    valid contract; and confirm ids carry the ``ctr_``/``cnd_`` prefixes.
    """
    # (a) zero conditions -> rejected
    with pytest.raises(ValidationError):
        OutcomeContract(name="persist report", version="1", conditions=[])

    # (b) more than 100 conditions -> rejected
    with pytest.raises(ValidationError):
        OutcomeContract(
            name="persist report",
            version="1",
            conditions=[_condition(f"src_{i}") for i in range(101)],
        )

    # (c) empty name -> rejected
    with pytest.raises(ValidationError):
        OutcomeContract(name="", version="1", conditions=[_condition()])

    # (d) name longer than 128 chars -> rejected
    with pytest.raises(ValidationError):
        OutcomeContract(name="x" * 129, version="1", conditions=[_condition()])

    # Valid contract constructs and mints correctly prefixed ids.
    contract = OutcomeContract(
        name="persist report",
        version="1",
        conditions=[_condition()],
    )
    assert contract.id.startswith(CONTRACT_ID_PREFIX)
    assert len(contract.conditions) == 1
    assert contract.conditions[0].id.startswith(CONDITION_ID_PREFIX)


def test_boundary_condition_counts_accepted() -> None:
    """Exactly 1 and exactly 100 conditions are both accepted (inclusive bounds)."""
    one = OutcomeContract(name="n", version="1", conditions=[_condition()])
    assert len(one.conditions) == 1

    hundred = OutcomeContract(
        name="n",
        version="1",
        conditions=[_condition(f"src_{i}") for i in range(100)],
    )
    assert len(hundred.conditions) == 100


def test_boundary_name_lengths_accepted() -> None:
    """Names of length 1 and 128 are both accepted (inclusive bounds)."""
    assert OutcomeContract(name="a", version="1", conditions=[_condition()]).name == "a"
    long_name = "y" * 128
    contract = OutcomeContract(name=long_name, version="1", conditions=[_condition()])
    assert contract.name == long_name


def test_condition_defaults() -> None:
    """A condition defaults to a 5000 ms window and ``required=True``."""
    cond = _condition()
    assert cond.observation_window_ms == 5000
    assert cond.required is True
    assert cond.id.startswith(CONDITION_ID_PREFIX)


def test_ids_are_unique_per_instance() -> None:
    """Distinct instances receive distinct prefixed ids."""
    a = OutcomeContract(name="n", version="1", conditions=[_condition()])
    b = OutcomeContract(name="n", version="1", conditions=[_condition()])
    assert a.id != b.id
    assert a.conditions[0].id != b.conditions[0].id


@given(
    name=st.text(min_size=1, max_size=128),
    count=st.integers(min_value=1, max_value=100),
)
def test_in_bounds_contracts_always_construct(name: str, count: int) -> None:
    """Any name of length 1-128 with 1-100 conditions constructs successfully.

    Property-based coverage of the accepted input space for the bounds.
    """
    contract = OutcomeContract(
        name=name,
        version="1",
        conditions=[_condition(f"src_{i}") for i in range(count)],
    )
    assert 1 <= len(contract.name) <= 128
    assert 1 <= len(contract.conditions) <= 100
    assert contract.id.startswith(CONTRACT_ID_PREFIX)
