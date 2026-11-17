"""Tests for the Task 4.1 Virtual_Clock abstraction and its three backings.

These exercise the three backings the design requires — a manually advanced
test clock, a wall-clock real-time clock, and an accelerated laboratory clock —
plus the deterministic, pure Observation_Window expiry math. The accelerated
test proves a 5000 ms logical window is reached WITHOUT a real ~5s sleep by
measuring that wall-clock elapsed stays far below the logical window.

Scope: Task 4.1 only. As-of admissibility (``admissible()``) is Task 4.2 and is
not tested here; these boundary tests cover ONLY the pure expiry math.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest
from hauntgraph.engine import clock as clock_module
from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    RealTimeClock,
    VirtualClock,
)

START = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
WINDOW_MS = 5000


def test_virtual_clock_backings() -> None:
    """Completion check: all three backings behave as designed.

    * the manual clock advances logical time ONLY via ``advance()`` and is
      deterministic;
    * the real-time backing reflects wall-clock (``now()`` increases and
      ``advance()`` is a harmless no-op);
    * the accelerated backing advances LOGICAL time across a 5000 ms window
      WITHOUT a real ~5s sleep (measured wall-clock elapsed far below the
      logical window).
    """
    # --- Manual clock: deterministic, advances only via advance() ---
    manual = ManualClock(start=START)
    assert isinstance(manual, VirtualClock)
    assert manual.now() == START
    # now() does not change on its own, no matter how much wall time passes.
    time.sleep(0.01)
    assert manual.now() == START
    manual.advance(WINDOW_MS)
    assert manual.now() == START + timedelta(milliseconds=WINDOW_MS)
    # Fully deterministic: identical advances from an identical start match
    # byte-for-byte.
    replay = ManualClock(start=START)
    replay.advance(1000)
    replay.advance(4000)
    assert replay.now() == manual.now()
    # TestClock is an alias for the manual clock.
    assert clock_module.TestClock is ManualClock

    # --- Real-time clock: reflects wall-clock; advance() is a no-op ---
    rt = RealTimeClock()
    assert isinstance(rt, VirtualClock)
    t0 = rt.now()
    assert t0.tzinfo is not None  # timezone-aware UTC
    time.sleep(0.01)
    t1 = rt.now()
    assert t1 > t0  # wall-clock advanced on its own
    before = rt.now()
    assert rt.advance(123_456) is None  # harmless no-op
    after = rt.now()
    # advance() did not jump the clock forward by anywhere near 123s.
    assert (after - before) < timedelta(seconds=1)

    # --- Accelerated clock: logical time reaches a 5000 ms window with no real
    #     ~5s sleep. Use explicit advance for exact determinism. ---
    accel = AcceleratedClock(factor=1000.0, start=START)
    assert isinstance(accel, VirtualClock)
    expiry = accel.window_expiry(START, WINDOW_MS)
    wall_start = time.monotonic()
    accel.advance(WINDOW_MS)
    reached = accel.now()
    wall_elapsed = time.monotonic() - wall_start
    # Logical time reached (met or passed) the 5-logical-second deadline...
    assert reached >= expiry
    # ...while real wall-clock elapsed is far below the 5s logical window.
    assert wall_elapsed < 0.5, f"accelerated window took {wall_elapsed:.3f}s of real time"


def test_window_expiry_is_pure_and_deterministic() -> None:
    """``window_expiry`` is ``start + window_ms`` regardless of clock/elapsed time."""
    expected = START + timedelta(milliseconds=WINDOW_MS)
    for clock in (
        ManualClock(start=START),
        RealTimeClock(),
        AcceleratedClock(factor=500.0, start=START),
    ):
        assert clock.window_expiry(START, WINDOW_MS) == expected
    # Independent of logical now(): advancing the manual clock does not move the
    # computed deadline for a given start.
    manual = ManualClock(start=START)
    manual.advance(10_000)
    assert manual.window_expiry(START, WINDOW_MS) == expected


def test_observation_window_boundary_math() -> None:
    """Observation_Window boundary: AT expiry is within (<=), one ms past is after.

    This sets up the 4.2 / R3 window semantics but asserts ONLY the pure expiry
    arithmetic here (no admissibility logic).
    """
    manual = ManualClock(start=START)
    expiry = manual.window_expiry(START, WINDOW_MS)

    at_expiry = START + timedelta(milliseconds=WINDOW_MS)
    one_ms_after = START + timedelta(milliseconds=WINDOW_MS + 1)
    one_ms_before = START + timedelta(milliseconds=WINDOW_MS - 1)

    # A capture exactly AT expiry is within the window boundary (<=).
    assert at_expiry <= expiry
    assert at_expiry == expiry
    # One millisecond past expiry is strictly after the window.
    assert one_ms_after > expiry
    assert not (one_ms_after <= expiry)
    # One millisecond before expiry is strictly within the window.
    assert one_ms_before < expiry


def test_window_expiry_zero_window_is_start() -> None:
    """A zero-length window expires exactly at ``start``."""
    manual = ManualClock(start=START)
    assert manual.window_expiry(START, 0) == START


def test_clocks_reject_negative_and_naive_inputs() -> None:
    """Negative advances/windows and naive (non-UTC-aware) starts are rejected."""
    manual = ManualClock(start=START)
    with pytest.raises(ValueError):
        manual.advance(-1)
    with pytest.raises(ValueError):
        manual.window_expiry(START, -1)
    with pytest.raises(ValueError):
        ManualClock(start=datetime(2025, 1, 1, 12, 0, 0))  # naive, no tzinfo
    with pytest.raises(ValueError):
        AcceleratedClock(factor=0.0)
    with pytest.raises(ValueError):
        AcceleratedClock(factor=-1.0)


def test_accelerated_clock_logical_is_monotonic_and_utc() -> None:
    """Accelerated logical time only moves forward and stays UTC-aware."""
    accel = AcceleratedClock(factor=1000.0, start=START)
    samples = [accel.now() for _ in range(5)]
    for earlier, later in zip(samples, samples[1:], strict=False):
        assert later >= earlier
    assert all(s.tzinfo is not None for s in samples)
    accel.advance(2500)
    assert accel.now() >= START + timedelta(milliseconds=2500)
