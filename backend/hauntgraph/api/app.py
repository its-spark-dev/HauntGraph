"""Minimal FastAPI application factory (Task 1.6).

This factory exists so the early deployment smoke check has a real ASGI app to
stand up. It intentionally wires only the health router for now; the full
contract/evidence/verdict/graph/event endpoints are added later (Tasks 12.x)
by extending this factory rather than replacing it.
"""

from __future__ import annotations

from fastapi import FastAPI

from hauntgraph import __version__
from hauntgraph.api.health import router as health_router


def create_app() -> FastAPI:
    """Build and return the HauntGraph FastAPI application.

    Later tasks register additional routers here. Keeping construction in a
    factory keeps the app importable as ``hauntgraph.api.app:app`` for uvicorn
    while remaining easy to instantiate in tests.
    """
    app = FastAPI(
        title="HauntGraph",
        version=__version__,
        description=("Evidence-driven outcome verification for AI agents and workflows."),
    )
    app.include_router(health_router)
    return app


#: Module-level app instance so deployment tooling can target
#: ``hauntgraph.api.app:app`` (e.g. ``uvicorn hauntgraph.api.app:app``).
app = create_app()
