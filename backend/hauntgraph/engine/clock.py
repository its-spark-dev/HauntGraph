"""Virtual_Clock abstraction (Task 4.1) — Correction #1, clock-domain consistency.

This module implements the injectable :class:`VirtualClock` time source the
Scenario_Runner and Verification_Engine use for deterministic Observation_Window
evaluation. It provides the protocol plus the three backings the design calls
for.

**Two clock domains, never mixed.** Everything in this module operates in the
*logical* (Virtual_Clock) domain: ``now()`` yields logical time and
``window_expiry()`` computes a logical deadline. The display-only wall-clock
``audit_ts`` field that lives on evidence records is a *separate* domain and is
deliberately never read, computed, or returned here. Keeping logical
verification time strictly separate from wall-clock audit time is what lets the
accelerated backing advance logical time without corrupting any verdict math:
every comparison the engine performs (``capture_ts <= now``,
``ingestion_marker <= now``, ``capture_ts <= window_expiry``) stays inside the
logical domain.

The three backings:

* :class:`ManualClock` — a deterministic, manually advanced test/demo clock.
  ``now()`` returns a fixed logical instant that changes *only* via
  ``advance()``; it is fully deterministic and never reads wall-clock time.
* :class:`RealTimeClock` — a wall-clock-backed clock for local/offline live
  runs. ``now()`` returns the current UTC instant; ``advance()`` is an
  intentional no-op (see its docstring) so the *same* evaluation code runs
  unchanged whether time is driven manually or by the wall clock.
* :class:`AcceleratedClock` — the public-demo "laboratory time" clock. Logical
  time advances faster than wall-clock by a configurable factor (and may also be
  advanced explicitly), so a 5000 ms logical Observation_Window is reached in a
  tiny fraction of a real second **without any real sleeping**. Only the clock
  is accelerated; the executed scenario code and committed reads remain genuine.

No threads, event loops, background tasks, or real ``sleep`` calls are used for
logical window timing anywhere in this module. ``window_expiry`` is a pure
function of its arguments and is independent of real elapsed time.

Scope note: this is Task 4.1 only. As-of admissibility / ``admissible()``
filtering is Task 4.2 and is intentionally *not* implemented here.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol, runtime_checkable


@runtime_checkable
class VirtualClock(Protocol):
    """Deterministic, injectable logical time source for window evaluation.

    All three methods operate purely in the logical (Virtual_Clock) domain.
    Implementations MUST return timezone-aware UTC datetimes from :meth:`now`
    and :meth:`window_expiry`, and MUST NOT consult the wall-clock ``audit_ts``
    domain for any timing decision.
    """

    def now(self) -> datetime:
        """Return the current *logical* time as a timezone-aware UTC datetime."""
        ...

    def advance(self, delta_ms: int) -> None:
        """Advance logical time by ``delta_ms`` milliseconds (test/demo control).

        Backings that track an externally controlled logical clock (manual and
        accelerated) move their logical "now" forward. A wall-clock backing
        treats this as a harmless no-op.
        """
        ...

    def window_expiry(self, start: datetime, window_ms: int) -> datetime:
        """Return the deterministic logical deadline ``start + window_ms``.

        Pure function of its arguments: the result depends only on ``start`` and
        ``window_ms``, never on real elapsed time or on :meth:`now`.
        """
        ...


def _pure_window_expiry(start: datetime, window_ms: int) -> datetime:
    """Compute ``start + window_ms`` as a logical deadline (shared pure helper).

    This is the single source of the Observation_Window deadline math used by
    every backing. It is deliberately independent of :meth:`now` and of any
    real elapsed time so the deadline is identical under every clock.
    """
    if window_ms < 0:
        raise ValueError("window_ms must be non-negative")
    return start + timedelta(milliseconds=window_ms)


class ManualClock:
    """Deterministic, manually advanced test/demo clock.

    ``now()`` returns a fixed logical instant that changes ONLY via
    :meth:`advance`. It never reads wall-clock time, so repeated runs that apply
    the same advances are byte-for-byte reproducible.
    """

    def __init__(self, start: datetime | None = None) -> None:
        """Start at ``start`` (default: the Unix epoch in UTC).

        A fixed default epoch keeps the clock fully deterministic across runs.
        """
        if start is None:
            start = datetime(1970, 1, 1, tzinfo=UTC)
        self._now = _require_utc(start)

    def now(self) -> datetime:
        """Return the current fixed logical time."""
        return self._now

    def advance(self, delta_ms: int) -> None:
        """Move logical time forward by ``delta_ms`` milliseconds.

        This is the only way logical time changes on a manual clock.
        """
        if delta_ms < 0:
            raise ValueError("delta_ms must be non-negative")
        self._now = self._now + timedelta(milliseconds=delta_ms)

    def window_expiry(self, start: datetime, window_ms: int) -> datetime:
        """Return the pure logical deadline ``start + window_ms``."""
        return _pure_window_expiry(start, window_ms)


# ``TestClock`` is a readable alias for the manually advanced clock used by the
# test suite and the deterministic demo.
TestClock = ManualClock


class RealTimeClock:
    """Wall-clock-backed clock for local/offline live runs.

    ``now()`` returns the current UTC instant, so logical time simply follows
    the wall clock here. :meth:`advance` is an intentional no-op: under a real
    clock you cannot (and must not) fast-forward wall-clock time, and the design
    requires that the *same* evaluation code run unchanged whether time is
    driven manually or by the wall clock. Leaving ``advance`` as a harmless
    no-op lets engine code call it uniformly without special-casing the backing.
    """

    def now(self) -> datetime:
        """Return the current wall-clock time as a timezone-aware UTC datetime."""
        return datetime.now(UTC)

    def advance(self, delta_ms: int) -> None:
        """No-op: wall-clock time cannot be fast-forwarded (see class docstring)."""
        return None

    def window_expiry(self, start: datetime, window_ms: int) -> datetime:
        """Return the pure logical deadline ``start + window_ms``."""
        return _pure_window_expiry(start, window_ms)


class AcceleratedClock:
    """Accelerated "laboratory time" clock for public bounded demos.

    Logical time advances FASTER than wall-clock by a configurable ``factor``
    and may additionally be advanced explicitly via :meth:`advance`. This lets a
    5000 ms logical Observation_Window be reached in a tiny fraction of a real
    second **without any real sleeping** — the deadline is crossed by arithmetic,
    not by waiting.

    Logical-vs-wall mapping. Logical "now" is::

        logical_now = base_logical + (wall_elapsed_since_anchor * factor)
                                   + total_explicit_advance

    where ``wall_elapsed_since_anchor`` is how much real time has passed since
    the clock was created (or last re-anchored) and ``total_explicit_advance``
    accumulates every :meth:`advance` call. With ``factor`` large (default
    1000x) even the wall-clock-coupled term races ahead, but demos should prefer
    explicit :meth:`advance` for exact determinism: advancing by 5000 ms reaches
    a 5-logical-second deadline immediately, regardless of how little real time
    has elapsed. The clock monotonically increases and never goes backwards.

    This backing never calls ``time.sleep`` for the logical window; it only
    *reads* a wall-clock reference to offer an optional accelerated coupling.
    """

    def __init__(self, factor: float = 1000.0, start: datetime | None = None) -> None:
        """Accelerate logical time by ``factor`` relative to wall-clock.

        ``factor`` must be positive. ``start`` sets the initial logical instant
        (default: the Unix epoch in UTC) so pure explicit-advance usage is fully
        deterministic.
        """
        if factor <= 0:
            raise ValueError("factor must be positive")
        if start is None:
            start = datetime(1970, 1, 1, tzinfo=UTC)
        self._factor = factor
        self._base_logical = _require_utc(start)
        self._explicit_advance_ms = 0.0
        # Wall-clock anchor used only to offer the accelerated coupling term.
        # A monotonic reference avoids system-clock adjustments perturbing it.
        self._wall_anchor = time.monotonic()
        self._last_logical = self._base_logical

    def now(self) -> datetime:
        """Return the current accelerated logical time (monotonically increasing)."""
        wall_elapsed_s = time.monotonic() - self._wall_anchor
        accelerated_ms = wall_elapsed_s * 1000.0 * self._factor
        logical = self._base_logical + timedelta(
            milliseconds=self._explicit_advance_ms + accelerated_ms
        )
        # Guard monotonicity defensively; the terms above are non-decreasing.
        if logical < self._last_logical:
            logical = self._last_logical
        self._last_logical = logical
        return logical

    def advance(self, delta_ms: int) -> None:
        """Advance logical time by ``delta_ms`` milliseconds arithmetically.

        No real sleeping occurs: the logical deadline is reached by adding to the
        accumulated logical offset, which is exactly how a 5000 ms window is
        crossed in a fraction of a real second.
        """
        if delta_ms < 0:
            raise ValueError("delta_ms must be non-negative")
        self._explicit_advance_ms += float(delta_ms)

    def window_expiry(self, start: datetime, window_ms: int) -> datetime:
        """Return the pure logical deadline ``start + window_ms``."""
        return _pure_window_expiry(start, window_ms)


def _require_utc(value: datetime) -> datetime:
    """Return ``value`` as a timezone-aware UTC datetime, rejecting naive input.

    Logical time is always timezone-aware UTC; a naive datetime would make
    comparisons ambiguous, so it is rejected rather than silently assumed UTC.
    """
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware (UTC)")
    return value.astimezone(UTC)


ClockBacking = Literal["manual", "accelerated", "real_time"]


def clock_backing_of(clock: object) -> ClockBacking | None:
    """Name the backing of a server-constructed clock instance (never client input).

    Returns ``None`` for an unrecognised clock type, so nothing is guessed.
    """
    if isinstance(clock, AcceleratedClock):
        return "accelerated"
    if isinstance(clock, RealTimeClock):
        return "real_time"
    if isinstance(clock, ManualClock):
        return "manual"
    return None


__all__ = [
    "AcceleratedClock",
    "ClockBacking",
    "ManualClock",
    "RealTimeClock",
    "TestClock",
    "VirtualClock",
    "clock_backing_of",
]
