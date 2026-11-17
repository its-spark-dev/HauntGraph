"""Shared helpers for the REST API tests (Task 12.1): real app, real DB, no mocks."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.limits import ENV_LIMITS, PROFILE_UNLIMITED, ApiLimits
from hauntgraph.engine.clock import ManualClock
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.store.repository import EvidenceRepository

# Public-demo limits are ON by default. The pre-existing API tests exercise behaviour, not
# limits, so they opt out explicitly: this module is imported by every one of them, and
# the profile makes their direct ``create_app(...)`` calls unlimited. Tests of the limits
# themselves (test_public_demo_*.py) always pass explicit ``ApiLimits``.
os.environ[ENV_LIMITS] = PROFILE_UNLIMITED

SCENARIO_URL = "/scenarios/phantom_success/run"

FORBIDDEN_KEYS = {
    "provenance_mac",
    "mac",
    "hmac",
    "key",
    "provenance_key",
    "secret",
    "path",
    "db_path",
    "evidence_db_path",
    "sql",
}


def make_client(db: Path) -> TestClient:
    return TestClient(create_app(db_path=db, limits=ApiLimits.unlimited()))


def run(client: TestClient, impl: str, *, fault: str = "on", seed: int = 1234) -> dict[str, Any]:
    resp = client.post(SCENARIO_URL, json={"impl": impl, "fault": fault, "seed": seed})
    assert resp.status_code == 200, resp.text
    return resp.json()


def open_repo(db: Path, *, hours: int = 1) -> EvidenceRepository:
    """A direct repository on the same file, with a clock later than the runs."""
    from datetime import timedelta

    return EvidenceRepository.open(
        str(db), clock=ManualClock(start=LOGICAL_START + timedelta(hours=hours))
    )


def walk(value: Any) -> Iterator[tuple[str | None, Any]]:
    """Yield every ``(key, scalar)`` pair in a JSON document (key None for list items)."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k, v if not isinstance(v, (dict, list)) else None
            yield from walk(v)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def assert_no_secrets(body: Any, db: Path) -> None:
    for key, scalar in walk(body):
        assert key not in FORBIDDEN_KEYS, f"forbidden key {key!r} in response"
        if isinstance(scalar, str):
            assert str(db) not in scalar and db.name not in scalar
            assert ".sqlite3" not in scalar
            assert "/hauntgraph/reports" not in scalar
