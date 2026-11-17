"""Verification_Engine (verdict evaluation and claim alignment).

The Virtual_Clock abstraction (Task 4.1) lives in :mod:`hauntgraph.engine.clock`
and is re-exported here, alongside the Stage-1 per-condition evaluation (Task
6.1, :mod:`hauntgraph.engine.stage1`) and the manifest equivalence check (Task
13.1, :mod:`hauntgraph.engine.equivalence`). Aggregation and claim-alignment
logic are implemented in later tasks (7.x).
"""

from __future__ import annotations

from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    RealTimeClock,
    TestClock,
    VirtualClock,
)
from hauntgraph.engine.equivalence import (
    EquivalenceResult,
    FieldDigest,
    FieldMatch,
    check_equivalence,
)
from hauntgraph.engine.stage1 import ConditionEvaluation, evaluate_condition

__all__ = [
    "AcceleratedClock",
    "ConditionEvaluation",
    "EquivalenceResult",
    "FieldDigest",
    "FieldMatch",
    "ManualClock",
    "RealTimeClock",
    "TestClock",
    "VirtualClock",
    "check_equivalence",
    "evaluate_condition",
]
