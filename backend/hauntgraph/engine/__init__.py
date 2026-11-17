"""Verification_Engine (verdict evaluation and claim alignment).

The Virtual_Clock abstraction (Task 4.1) lives in :mod:`hauntgraph.engine.clock`
and is re-exported here. Per-condition evaluation, aggregation, and
claim-alignment logic are implemented in later tasks (4.2, 6.x-8.x).
"""

from __future__ import annotations

from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    RealTimeClock,
    TestClock,
    VirtualClock,
)

__all__ = [
    "AcceleratedClock",
    "ManualClock",
    "RealTimeClock",
    "TestClock",
    "VirtualClock",
]
