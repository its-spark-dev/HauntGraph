"""Health endpoint for early deployment smoke checks (Task 1.6).

This is a deliberately tiny, self-contained liveness route. It carries no
dependency on the Evidence_Store, the verdict engine, or the Fault Lab, so it
can answer before any feature code exists and stays cheap to call from a
deploy/health probe. Richer readiness checks (store connectivity, bound
contracts) belong to the REST API work in Tasks 12.x, not here.
"""

from __future__ import annotations

from fastapi import APIRouter

#: Router mounted by the app factory. Kept separate from the factory so later
#: tasks can compose additional routers without touching this file.
router = APIRouter(tags=["health"])


@router.get("/health")
@router.get("/healthz")
def health() -> dict[str, str]:
    """Return a minimal liveness payload.

    A plain ``{"status": "ok"}`` body with HTTP 200 is all the deployment
    smoke check asserts on. Both ``/health`` and ``/healthz`` are exposed so
    the check works regardless of the probe convention a host expects.
    """
    return {"status": "ok"}
