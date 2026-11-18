"""The TEST-ONLY run gate (Task 18.2): off by default, refused without both test flags,
holds a run slot until released or timed out, and adds no route."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.config import ENV_TEST_HOOKS, ENV_TEST_RUN_GATE_DIR
from hauntgraph.api.limits import ENV_LIMITS, ApiLimits

from tests.api_support import SCENARIO_URL

BODY = {"impl": "buggy", "fault": "on", "seed": 1}


def _gated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slots: int = 1):
    gate = tmp_path / "gate"
    gate.mkdir()
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    monkeypatch.setenv(ENV_TEST_HOOKS, "1")
    monkeypatch.setenv(ENV_TEST_RUN_GATE_DIR, str(gate))
    limits = ApiLimits(max_concurrent_runs=slots, write_requests=None, read_requests=None)
    return create_app(db_path=tmp_path / "e.db", limits=limits), gate


def _wait_in_flight(app, n: int) -> None:
    deadline = time.monotonic() + 10
    while app.state.settings.slots.in_flight < n:
        assert time.monotonic() < deadline, "run never took its slot"
        time.sleep(0.01)


def test_gate_off_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_TEST_RUN_GATE_DIR, raising=False)
    app = create_app(db_path=tmp_path / "e.db", limits=ApiLimits.unlimited())
    assert app.state.settings.run_gate_dir is None
    assert TestClient(app).post(SCENARIO_URL, json=BODY).status_code == 200


def test_gate_refused_without_test_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_TEST_RUN_GATE_DIR, str(tmp_path))
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    monkeypatch.delenv(ENV_TEST_HOOKS, raising=False)
    with pytest.raises(ValueError, match="test-only"):
        create_app(db_path=tmp_path / "e.db")


def test_gate_refused_without_explicit_limits_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_TEST_RUN_GATE_DIR, str(tmp_path))
    monkeypatch.setenv(ENV_TEST_HOOKS, "1")
    monkeypatch.delenv(ENV_LIMITS, raising=False)
    with pytest.raises(ValueError, match="test-only"):
        create_app(db_path=tmp_path / "e.db")


def test_gate_requires_existing_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_TEST_RUN_GATE_DIR, str(tmp_path / "missing"))
    monkeypatch.setenv(ENV_TEST_HOOKS, "1")
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    with pytest.raises(ValueError, match="existing directory"):
        create_app(db_path=tmp_path / "e.db")


def test_held_run_occupies_slot_and_releases_on_gate_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, gate = _gated_app(tmp_path, monkeypatch)
    client = TestClient(app)
    result: dict[str, int] = {}

    def held() -> None:
        result["status"] = client.post(SCENARIO_URL, json=BODY).status_code

    t = threading.Thread(target=held)
    t.start()
    _wait_in_flight(app, 1)
    refused = client.post(SCENARIO_URL, json=BODY)
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "at_capacity"
    assert refused.headers["retry-after"] == "2"
    assert "status" not in result  # still held

    (gate / "release").write_text("")
    t.join(timeout=15)
    assert result == {"status": 200}
    assert app.state.settings.slots.in_flight == 0
    assert client.post(SCENARIO_URL, json=BODY).status_code == 200


def test_held_run_proceeds_and_frees_slot_on_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _gate = _gated_app(tmp_path, monkeypatch)
    app.state.settings.run_gate_timeout_seconds = 0.3
    started = time.monotonic()
    resp = TestClient(app).post(SCENARIO_URL, json=BODY)
    assert resp.status_code == 200
    assert time.monotonic() - started >= 0.3
    assert app.state.settings.slots.in_flight == 0


def test_gate_adds_no_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_TEST_RUN_GATE_DIR, raising=False)
    plain = create_app(db_path=tmp_path / "a.db", limits=ApiLimits.unlimited())
    gated, _ = _gated_app(tmp_path, monkeypatch)
    assert plain.openapi() == gated.openapi()
