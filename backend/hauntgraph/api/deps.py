"""Request dependencies (Task 12.1).

One repository connection per request, opened and closed inside the endpoint's
own thread (sqlite connections are thread-bound, and FastAPI may run a generator
dependency's setup and teardown on different worker threads, so the connection
is managed with a plain context manager inside the endpoint instead).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Request

from hauntgraph.api.config import ApiSettings
from hauntgraph.engine.clock import RealTimeClock, VirtualClock
from hauntgraph.store.repository import EvidenceRepository


def get_settings(request: Request) -> ApiSettings:
    settings = request.app.state.settings
    assert isinstance(settings, ApiSettings)
    return settings


@contextmanager
def open_repo(
    settings: ApiSettings, clock: VirtualClock | None = None
) -> Iterator[EvidenceRepository]:
    """Open a per-request repository on the SERVER-configured evidence DB."""
    repo = EvidenceRepository.open(str(settings.resolve_db_path()), clock=clock or RealTimeClock())
    try:
        yield repo
    finally:
        repo.close()
