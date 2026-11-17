"""Task 14.2: the declared local contract file and the artifact predicate vocabulary."""

from __future__ import annotations

import json

import pytest
from hauntgraph.artifact.contract_file import (
    ContractFileError,
    evaluate_pointer_predicate,
    parse_contract_file,
    parse_pointer,
    resolve_pointer,
)
from hypothesis import given
from hypothesis import strategies as st


def _contract(*conds: dict) -> bytes:
    return json.dumps({"name": "c", "version": "1", "conditions": list(conds)}).encode()


def _cond(source: str, operator: str, **pred) -> dict:
    return {"observable_source": source, "predicate": {"operator": operator, **pred}}


def test_valid_contract_parses_into_existing_models():
    contract = parse_contract_file(
        _contract(
            _cond("artifact:json", "exists"),
            {**_cond("artifact:/a/b", "less_than", expected=3), "observation_window_ms": 100},
        )
    )
    assert contract.name == "c" and len(contract.conditions) == 2
    assert contract.conditions[1].observation_window_ms == 100 and contract.conditions[0].required


@pytest.mark.parametrize("bad", ["", "a", "/a~", "/a~2", "/~"])
def test_malformed_pointers_rejected(bad):
    with pytest.raises(ValueError):
        parse_pointer(bad)


def test_pointer_unescaping_and_resolution():
    assert parse_pointer("/a~1b/m~0n") == ["a/b", "m~n"]
    doc = {"a/b": {"m~n": [10, {"k": None}]}}
    assert resolve_pointer(doc, ["a/b", "m~n", "1", "k"]) == (True, None)
    assert resolve_pointer(doc, ["a/b", "m~n", "01"]) == (False, None)
    assert resolve_pointer(doc, ["a/b", "m~n", "-"]) == (False, None)
    assert resolve_pointer(doc, ["a/b", "m~n", "9"]) == (False, None)
    assert resolve_pointer(doc, ["a/b", "x"]) == (False, None)
    assert resolve_pointer(5, ["x"]) == (False, None)


@pytest.mark.parametrize(
    ("op", "expected", "found", "value", "holds"),
    [
        ("exists", None, True, None, True),
        ("exists", None, False, None, False),
        ("not_exists", None, False, None, True),
        ("not_exists", None, True, 1, False),
        ("equals", "ok", True, "ok", True),
        ("equals", "ok", True, "no", False),
        ("equals", 1, True, 1.0, True),
        ("equals", 1, True, True, False),  # bool is not a number
        ("equals", True, True, 1, False),
        ("equals", "1", True, 1, False),  # type mismatch => negative, not an error
        ("equals", "ok", False, None, False),
        ("not_equals", "ok", True, "no", True),
        ("not_equals", "ok", True, 3, True),
        ("not_equals", "ok", True, "ok", False),
        ("not_equals", "ok", False, None, False),
        ("greater_than", 80, True, 91.5, True),
        ("greater_than", 80, True, 80, False),
        ("greater_than", 80, True, "99", False),
        ("greater_than", 80, True, True, False),
        ("less_than", 3, True, 2, True),
        ("less_than", 3, True, None, False),
    ],
)
def test_pointer_predicate_table(op, expected, found, value, holds):
    assert evaluate_pointer_predicate(op, expected, found, value) is holds


@given(st.integers(-(10**6), 10**6), st.integers(-(10**6), 10**6))
def test_numeric_comparisons_agree_with_python(a, b):
    assert evaluate_pointer_predicate("greater_than", b, True, a) is (a > b)
    assert evaluate_pointer_predicate("less_than", b, True, a) is (a < b)
    assert evaluate_pointer_predicate("equals", b, True, a) is (a == b)


@given(st.one_of(st.text(), st.integers(), st.booleans(), st.none(), st.lists(st.integers())))
def test_non_numeric_values_are_never_greater_or_less(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return
    assert evaluate_pointer_predicate("greater_than", 0, True, value) is False
    assert evaluate_pointer_predicate("less_than", 0, True, value) is False


@pytest.mark.parametrize(
    "raw",
    [
        _cond("artifact:/a", "exists", expected="x"),
        _cond("artifact:json", "not_exists"),
        _cond("artifact:json", "exists", expected=True),
        _cond("artifact:", "exists"),
        _cond("ARTIFACT:/a", "exists"),
        _cond("artifact:/a", "greater_than", expected=True),
        _cond("artifact:/a", "less_than"),
        {**_cond("artifact:/a", "exists"), "observation_window_ms": 0},
        {**_cond("artifact:/a", "exists"), "observation_window_ms": "5"},
        {**_cond("artifact:/a", "exists"), "required": "yes"},
        {**_cond("artifact:/a", "exists"), "unknown": 1},
    ],
)
def test_unsupported_conditions_rejected(raw):
    with pytest.raises(ContractFileError):
        parse_contract_file(_contract(raw))
