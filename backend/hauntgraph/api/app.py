"""FastAPI application factory (Task 1.6, extended by Task 12.1).

``create_app`` wires the health routes and the REST routers over the existing
orchestration and EvidenceRepository. The evidence DB path comes only from server
configuration: ``create_app(db_path=...)`` or ``HAUNTGRAPH_EVIDENCE_DB``.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from hauntgraph import __version__
from hauntgraph.api.config import DEV_FRONTEND_ORIGIN, settings_from_env
from hauntgraph.api.errors import install_error_handlers
from hauntgraph.api.health import router as health_router
from hauntgraph.api.routers import contracts, executions, fix_retest, graph, scenarios


def create_app(
    db_path: str | os.PathLike[str] | None = None,
    git_repo_path: str | os.PathLike[str] | None = None,
) -> FastAPI:
    """Build and return the HauntGraph FastAPI application.

    Nothing is created on disk here; the evidence DB file is created lazily on the
    first request that needs it.
    """
    app = FastAPI(
        title="HauntGraph",
        version=__version__,
        description=("Evidence-driven outcome verification for AI agents and workflows."),
    )
    app.state.settings = settings_from_env(
        Path(db_path) if db_path is not None else None,
        Path(git_repo_path) if git_repo_path is not None else None,
    )
    install_error_handlers(app)
    # Narrow CORS: only the Vite dev server, read/create verbs, JSON bodies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[DEV_FRONTEND_ORIGIN],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.include_router(health_router)
    app.include_router(contracts.router)
    app.include_router(scenarios.router)
    app.include_router(executions.router)
    app.include_router(graph.router)
    app.include_router(fix_retest.router)
    return app


#: Module-level app instance so deployment tooling can target
#: ``hauntgraph.api.app:app`` (e.g. ``uvicorn hauntgraph.api.app:app``).
app = create_app()
