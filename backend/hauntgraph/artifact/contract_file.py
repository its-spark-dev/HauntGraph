"""Declared local contract file for ``verify-artifact`` (Task 14.2).

A contract file is a small JSON document the local operator writes::

    {
      "name": "build-report",
      "version": "1",
      "conditions": [
        {"observable_source": "artifact:json",
         "predicate": {"operator": "exists"}},
        {"observable_source": "artifact:/status",
         "predicate": {"operator": "equals", "expected": "ok"}},
        {"observable_source": "artifact:/metrics/coverage",
         "predicate": {"operator": "greater_than", "expected": 80},
         "observation_window_ms": 5000,
         "required": true}
      ]
    }

It is parsed with a STRICT schema (unknown keys rejected at every level, no type
coercion) into the existing ``OutcomeContract`` model and then validated by the
existing ``validate_contract_submission``.

Supported ``observable_source`` vocabulary (tiny and explicit; anything else is
rejected at load time):

* ``artifact:json``: the artifact parses as UTF-8 JSON. Operator ``exists`` only.
* ``artifact:/pointer``: an RFC 6901 JSON Pointer into the parsed document.
  ``exists`` / ``not_exists`` test presence. ``equals`` / ``not_equals`` compare the
  value with ``expected`` (numbers numerically, strings and booleans by equality).
  ``greater_than`` / ``less_than`` need a numeric ``expected``. For ``equals``,
  ``greater_than`` and ``less_than`` a type mismatch is a NEGATIVE result, not an
  error. For ``not_equals`` a present value of another type is "not equal".

Full JSON Schema is out of scope: this is existence, validity, required-field and
simple type/value checking only.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr
from pydantic import ValidationError as PydanticValidationError

from hauntgraph.engine.contract_validation import (
    ContractValidationError,
    validate_contract_submission,
)
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate

SOURCE_PREFIX = "artifact:"
JSON_VALIDITY_SOURCE = "artifact:json"
MAX_WINDOW_MS = 3_600_000

_PRESENCE = frozenset({"exists", "not_exists"})
_NUMERIC_ONLY = frozenset({"greater_than", "less_than"})
_COMPARISON = frozenset({"equals", "not_equals", "greater_than", "less_than"})

_Expected = StrictStr | StrictInt | StrictFloat | StrictBool | None


class ContractFileError(Exception):
    """The contract file is invalid or uses an unsupported source/predicate."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _PredicateFile(_Strict):
    operator: Literal["exists", "not_exists", "equals", "not_equals", "greater_than", "less_than"]
    expected: _Expected = None
    description: StrictStr | None = Field(default=None, max_length=512)


class _ConditionFile(_Strict):
    observable_source: StrictStr = Field(min_length=1)
    predicate: _PredicateFile
    observation_window_ms: StrictInt = Field(default=5000, gt=0, le=MAX_WINDOW_MS)
    required: StrictBool = True


class _ContractFile(_Strict):
    name: StrictStr = Field(min_length=1, max_length=128)
    version: StrictStr = Field(min_length=1, max_length=64)
    conditions: list[_ConditionFile] = Field(min_length=1, max_length=100)


def parse_pointer(pointer: str) -> list[str]:
    """Parse an RFC 6901 pointer (must start with ``/``) into unescaped tokens."""
    if not pointer.startswith("/"):
        raise ValueError("a JSON Pointer must start with '/'")
    tokens = pointer[1:].split("/")
    out: list[str] = []
    for tok in tokens:
        i = 0
        while i < len(tok):
            if tok[i] == "~":
                if i + 1 >= len(tok) or tok[i + 1] not in "01":
                    raise ValueError("'~' must be followed by '0' or '1'")
                i += 2
            else:
                i += 1
        out.append(tok.replace("~1", "/").replace("~0", "~"))
    return out


def resolve_pointer(document: Any, tokens: list[str]) -> tuple[bool, Any]:
    """Return ``(found, value)`` for a parsed pointer; never raises."""
    current = document
    for tok in tokens:
        if isinstance(current, dict):
            if tok not in current:
                return False, None
            current = current[tok]
        elif isinstance(current, list):
            if not (tok == "0" or (tok.isascii() and tok.isdigit() and not tok.startswith("0"))):
                return False, None
            index = int(tok)
            if index >= len(current):
                return False, None
            current = current[index]
        else:
            return False, None
    return True, current


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _same_kind(a: Any, b: Any) -> bool:
    if _is_number(a) and _is_number(b):
        return True
    return type(a) is type(b) and isinstance(a, str | bool)


def evaluate_pointer_predicate(operator: str, expected: Any, found: bool, value: Any) -> bool:
    """Whether the predicate holds for a pointer lookup. Type mismatch => False."""
    if operator == "exists":
        return found
    if operator == "not_exists":
        return not found
    if not found:
        return False
    if operator == "not_equals":
        return not (_same_kind(value, expected) and value == expected)
    if not _same_kind(value, expected):
        return False
    if operator == "equals":
        return bool(value == expected)
    if operator == "greater_than":
        return _is_number(value) and bool(value > expected)
    if operator == "less_than":
        return _is_number(value) and bool(value < expected)
    return False


def _check_source_and_predicate(index: int, cond: _ConditionFile) -> None:
    label = f"condition #{index + 1}"
    source, pred = cond.observable_source, cond.predicate
    if source == JSON_VALIDITY_SOURCE:
        if pred.operator != "exists" or pred.expected is not None:
            raise ContractFileError(
                "unsupported_predicate",
                f"{label}: 'artifact:json' supports only the 'exists' operator without 'expected'",
            )
        return
    if not source.startswith(SOURCE_PREFIX + "/"):
        raise ContractFileError(
            "unsupported_source",
            f"{label}: unsupported observable_source {source!r}; supported: "
            "'artifact:json' or 'artifact:/json/pointer'",
        )
    try:
        parse_pointer(source[len(SOURCE_PREFIX) :])
    except ValueError as exc:
        raise ContractFileError(
            "bad_pointer", f"{label}: malformed JSON Pointer in {source!r}: {exc}"
        ) from exc
    if pred.operator in _PRESENCE:
        if pred.expected is not None:
            raise ContractFileError(
                "unsupported_predicate", f"{label}: '{pred.operator}' takes no 'expected'"
            )
    elif pred.expected is None:
        raise ContractFileError(
            "unsupported_predicate", f"{label}: '{pred.operator}' requires 'expected'"
        )
    elif pred.operator in _NUMERIC_ONLY and not _is_number(pred.expected):
        raise ContractFileError(
            "unsupported_predicate", f"{label}: '{pred.operator}' requires a numeric 'expected'"
        )
    elif pred.operator not in _COMPARISON:  # pragma: no cover - Literal guards this
        raise ContractFileError("unsupported_predicate", f"{label}: unsupported operator")


def parse_contract_file(data: bytes) -> OutcomeContract:
    """Parse and validate the bytes of a contract file. Raises :class:`ContractFileError`."""
    try:
        raw = json.loads(data.decode("utf-8"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ContractFileError("invalid_json", "contract file is not valid UTF-8 JSON") from exc
    if not isinstance(raw, dict):
        raise ContractFileError("invalid_schema", "contract file must be a JSON object")
    try:
        parsed = _ContractFile.model_validate(raw)
    except PydanticValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "<root>"
        raise ContractFileError(
            "invalid_schema", f"contract file schema error at {where}: {first['msg']}"
        ) from exc
    for i, cond in enumerate(parsed.conditions):
        _check_source_and_predicate(i, cond)
    contract = OutcomeContract(
        name=parsed.name,
        version=parsed.version,
        conditions=[
            ContractCondition(
                observable_source=c.observable_source,
                predicate=Predicate(
                    operator=c.predicate.operator,
                    expected=c.predicate.expected,
                    description=c.predicate.description,
                ),
                observation_window_ms=c.observation_window_ms,
                required=c.required,
            )
            for c in parsed.conditions
        ],
    )
    try:
        validate_contract_submission(contract)
    except ContractValidationError as exc:
        raise ContractFileError("invalid_contract", exc.message) from exc
    return contract


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-standard JSON constant {name}")


__all__ = [
    "JSON_VALIDITY_SOURCE",
    "SOURCE_PREFIX",
    "ContractFileError",
    "evaluate_pointer_predicate",
    "parse_contract_file",
    "parse_pointer",
    "resolve_pointer",
]
