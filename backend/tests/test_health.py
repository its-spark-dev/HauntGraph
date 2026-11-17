"""Tests for the minimal health endpoint (Task 1.6).

These avoid an HTTP client dependency (Starlette's TestClient needs ``httpx``,
which is not a project dependency) by asserting on the route handler and the
app wiring directly. The scripted deploy smoke (``deploy/smoke.sh``) separately
verifies the endpoint over real HTTP against a running uvicorn process.
"""

from __future__ import annotations

from hauntgraph.api.app import create_app
from hauntgraph.api.health import health


def test_health_handler_returns_ok_body() -> None:
    """The health handler returns the expected ok payload."""
    assert health() == {"status": "ok"}


def test_app_exposes_health_and_healthz_routes() -> None:
    """The app factory wires both /health and /healthz as GET endpoints.

    Asserted via the generated OpenAPI schema, which reliably lists mounted
    paths regardless of how the FastAPI version nests included routers.
    """
    app = create_app()
    paths = app.openapi()["paths"]
    assert "get" in paths["/health"]
    assert "get" in paths["/healthz"]
