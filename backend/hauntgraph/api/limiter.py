"""Per-client sliding-window rate limiter (Task 15.2). In-process only."""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from typing import Any


class SlidingWindowLimiter:
    """At most ``max_hits`` per ``window_s`` per key, with a bounded key table.

    Memory is at most ``max_keys * max_hits`` timestamps. When the table is full of
    live clients, NEW clients are rejected (fail closed) instead of evicting tracked
    ones, so a flood cannot reset another client's budget.
    """

    def __init__(
        self,
        max_hits: int,
        window_s: float,
        max_keys: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_hits = max_hits
        self._window = window_s
        self._max_keys = max_keys
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_purge = float("-inf")

    def __len__(self) -> int:
        with self._lock:
            return len(self._hits)

    def check(self, key: str) -> int | None:
        """Record a hit. Return ``None`` if allowed, else whole seconds to wait (>= 1)."""
        with self._lock:
            now = self._clock()
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= self._max_keys:
                    self._purge(now)
                    if len(self._hits) >= self._max_keys:
                        return max(1, math.ceil(self._window))
                hits = self._hits[key] = deque()
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= self._max_hits:
                return max(1, math.ceil(hits[0] + self._window - now))
            hits.append(now)
            return None

    def _purge(self, now: float) -> None:
        if now - self._last_purge < 1.0:
            return
        self._last_purge = now
        cutoff = now - self._window
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= cutoff]:
            del self._hits[key]


def client_key(scope: Mapping[str, Any], trusted_proxies: Iterable[str] = ()) -> str:
    """The rate-limit key: the socket peer, never a client-chosen header.

    ``X-Forwarded-For`` is honoured only when the immediate peer is a configured
    trusted proxy; then the right-most entry that is not itself a trusted proxy wins.
    """
    client = scope.get("client")
    peer = str(client[0]) if client else "unknown"
    trusted = set(trusted_proxies)
    if peer not in trusted:
        return peer
    values = [v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"x-forwarded-for"]
    hops = [h.strip() for value in values for h in value.split(",") if h.strip()]
    for hop in reversed(hops):
        if hop in trusted:
            continue
        try:
            return str(ipaddress.ip_address(hop))
        except ValueError:
            return peer  # malformed header from a trusted proxy: fall back to the peer
    return peer
