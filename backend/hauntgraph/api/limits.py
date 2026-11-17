"""Public-demo limits (Task 15.2).

Limits are ON by default (secure by default). ``HAUNTGRAPH_LIMITS=unlimited`` turns
them off for local development only; an unknown value fails at startup rather than
silently running unprotected. Every number below is a server decision; nothing in a
request can change it.

The in-process limiter and capacity guard protect ONE worker process. They give no
cross-worker (or cross-host) protection, so this API must not be deployed publicly
with several workers or without a fronting proxy that enforces its own limits.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

ENV_LIMITS = "HAUNTGRAPH_LIMITS"
ENV_TRUSTED_PROXIES = "HAUNTGRAPH_TRUSTED_PROXIES"
PROFILE_PUBLIC_DEMO = "public_demo"
PROFILE_UNLIMITED = "unlimited"


@dataclass(frozen=True)
class ApiLimits:
    """Bounds for one application instance. ``None`` means "not enforced"."""

    #: Mutating requests (POST) allowed per client per window.
    write_requests: int | None = 10
    #: Other requests (GET) allowed per client per window; health probes are exempt.
    read_requests: int | None = 120
    window_seconds: float = 60.0
    #: Upper bound on distinct clients tracked; a full table rejects NEW clients.
    max_tracked_clients: int = 10_000
    #: Scenario runs allowed at once in this process.
    max_concurrent_runs: int | None = 2
    #: Largest accepted request body, in bytes.
    max_body_bytes: int | None = 4096
    #: Executions retained in the evidence DB. Evidence is append-only: no eviction.
    max_retained_runs: int | None = 200
    #: Public demo accepts only the fixed fixture scenario (no client-supplied contracts).
    fixture_only: bool = True
    #: Reject/stale-sweep settings for report DBs under <tmp>/hauntgraph/reports.
    sweep_enabled: bool = True
    stale_report_seconds: float = 600.0
    sweep_interval_seconds: float = 60.0
    #: Peers allowed to set X-Forwarded-For. Empty: the header is ignored.
    trusted_proxies: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def unlimited(cls) -> ApiLimits:
        return cls(
            write_requests=None,
            read_requests=None,
            max_concurrent_runs=None,
            max_body_bytes=None,
            max_retained_runs=None,
            fixture_only=False,
            sweep_enabled=False,
        )

    @classmethod
    def from_env(cls) -> ApiLimits:
        profile = os.environ.get(ENV_LIMITS, PROFILE_PUBLIC_DEMO).strip().lower()
        if profile == PROFILE_UNLIMITED:
            base = cls.unlimited()
        elif profile == PROFILE_PUBLIC_DEMO:
            base = cls()
        else:
            raise ValueError(
                f"{ENV_LIMITS} must be {PROFILE_PUBLIC_DEMO!r} or {PROFILE_UNLIMITED!r}"
            )
        raw = os.environ.get(ENV_TRUSTED_PROXIES, "")
        proxies = frozenset(p.strip() for p in raw.split(",") if p.strip())
        if not proxies:
            return base
        from dataclasses import replace  # noqa: PLC0415

        return replace(base, trusted_proxies=proxies)
