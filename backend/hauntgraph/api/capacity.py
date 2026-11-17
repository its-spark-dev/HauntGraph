"""Non-blocking concurrency guard for scenario runs (Task 15.2). In-process only."""

from __future__ import annotations

import threading


class RunSlots:
    """A non-blocking bound on simultaneous runs. Excess callers are refused, not queued."""

    def __init__(self, limit: int | None) -> None:
        self._sem = threading.BoundedSemaphore(limit) if limit is not None else None
        self._lock = threading.Lock()
        self._in_flight = 0

    @property
    def in_flight(self) -> int:
        with self._lock:
            return self._in_flight

    def try_acquire(self) -> bool:
        if self._sem is not None and not self._sem.acquire(blocking=False):
            return False
        with self._lock:
            self._in_flight += 1
        return True

    def release(self) -> None:
        with self._lock:
            self._in_flight -= 1
        if self._sem is not None:
            self._sem.release()


def storage_full(retained: int, in_flight_others: int, cap: int | None) -> bool:
    """True when one more run would exceed the retained-run cap."""
    return cap is not None and retained + in_flight_others >= cap
