"""Public-demo sandbox bounds and request rejection (Task 15.2).

Real app, real SQLite, real pipeline. Where a test must hold a run open (to make runs
overlap) it wraps the real ``run_single_implementation`` with a gate; it never fakes a
result. Every test passes explicit ``ApiLimits`` so none depends on the environment.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.limiter import SlidingWindowLimiter, client_key
from hauntgraph.api.limits import ENV_LIMITS, ApiLimits
from hauntgraph.api.routers import scenarios as scenarios_router
from hauntgraph.api.sweep import sweep_stale_report_dbs
from hauntgraph.faultlab.report_db import reports_root
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.api_support import SCENARIO_URL
from tests.edge_support import reports_listing

ORIGIN = "http://localhost:5173"
HDR = {"Origin": ORIGIN}
#: Generous elsewhere so each test exercises exactly one limit.
BASE = ApiLimits(write_requests=1000, read_requests=1000, max_concurrent_runs=8)
UNSAFE_MARKERS = (".sqlite3", "Traceback", "provenance", "hmac", "/hauntgraph/", "secret-path")
REAL_RUN = scenarios_router.run_single_implementation


def make(tmp_path: Path, limits: ApiLimits = BASE) -> tuple[TestClient, Path]:
    db = tmp_path / "evidence.sqlite3"
    return TestClient(create_app(db_path=db, limits=limits), raise_server_exceptions=False), db


def post(client: TestClient, **body):
    return client.post(SCENARIO_URL, json={"impl": "buggy", **body}, headers=HDR)


def assert_retry_after_exposed(resp) -> None:
    """Browser JS can read Retry-After cross-origin only if CORS exposes it."""
    exposed = [h.strip().lower() for h in resp.headers["access-control-expose-headers"].split(",")]
    assert "retry-after" in exposed


def assert_safe_error(resp, status: int, code: str, db: Path | None = None) -> None:
    assert resp.status_code == status, resp.text
    assert resp.headers.get("access-control-allow-origin") == ORIGIN
    body = resp.json()
    assert set(body) == {"error"} and body["error"]["code"] == code
    for marker in (*UNSAFE_MARKERS, *((str(db), db.name) if db else ())):
        assert marker not in resp.text, marker


@pytest.fixture
def gate(monkeypatch):
    """Hold real runs open until released, recording how many are inside at once."""
    state = {"inside": 0, "peak": 0}
    release, lock = threading.Event(), threading.Lock()

    def gated(*args, **kwargs):
        with lock:
            state["inside"] += 1
            state["peak"] = max(state["peak"], state["inside"])
        try:
            assert release.wait(30)
            return REAL_RUN(*args, **kwargs)
        finally:
            with lock:
                state["inside"] -= 1

    monkeypatch.setattr(scenarios_router, "run_single_implementation", gated)
    state["release"] = release
    yield state
    release.set()


def wait_for(predicate, timeout=20.0) -> None:
    end = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


# --- unsafe input classes ---------------------------------------------------------


@pytest.mark.parametrize(
    "path,body",
    [
        ("/scenarios/../../etc/passwd/run", {"impl": "buggy"}),  # path in the name
        ("/scenarios/arbitrary_scenario/run", {"impl": "buggy"}),  # not the fixed set
        (SCENARIO_URL, {"impl": "buggy", "db_path": "/tmp/x.sqlite3"}),  # path field
        (SCENARIO_URL, {"impl": "__import__('os').system('id')"}),  # arbitrary code
        (SCENARIO_URL, {"impl": "buggy", "code": "print(1)"}),  # code field
        (SCENARIO_URL, {"impl": "buggy", "timeout_s": 3600}),  # unbounded runtime
        (SCENARIO_URL, {"impl": "buggy", "fault": 'custom:{"x":1}'}),  # free-form fault
        (SCENARIO_URL, {"impl": "buggy", "fault": {"kind": "kill"}}),  # fault injection spec
        (SCENARIO_URL, {"impl": "buggy", "seed": -1}),
        (SCENARIO_URL, {"impl": "buggy", "seed": 2_147_483_648}),
        (SCENARIO_URL, {"impl": "buggy", "seed": "1; DROP TABLE execution"}),
        (SCENARIO_URL, {"impl": "buggy", "seed": True}),
    ],
)
def test_public_demo_rejects_unsafe_requests(tmp_path, path, body):
    client, db = make(tmp_path)
    resp = client.post(path, json=body, headers=HDR)
    assert resp.status_code in (400, 404), resp.text
    assert resp.headers.get("access-control-allow-origin") == ORIGIN
    for marker in (*UNSAFE_MARKERS, "passwd", "DROP TABLE", str(db)):
        assert marker not in resp.text
    assert not db.exists() or _execution_count(db) == 0  # nothing ran, nothing stored


def test_public_demo_rejects_client_supplied_contracts(tmp_path):
    client, db = make(tmp_path, replace(BASE, fixture_only=True))
    resp = client.post(
        "/contracts",
        json={
            "name": "x",
            "conditions": [{"observable_source": "s", "predicate": {"operator": "exists"}}],
        },
        headers=HDR,
    )
    assert_safe_error(resp, 403, "fixture_only", db)


def _execution_count(db: Path) -> int:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM execution").fetchone()[0]
    finally:
        conn.close()


# --- body size --------------------------------------------------------------------


def test_oversized_body_gets_413_with_cors(tmp_path):
    client, db = make(tmp_path, replace(BASE, max_body_bytes=256))
    resp = client.post(
        SCENARIO_URL, content=b'{"impl":"buggy","pad":"' + b"a" * 5000 + b'"}', headers=HDR
    )
    assert_safe_error(resp, 413, "request_too_large", db)
    assert post(client).status_code == 200  # a normal request still works


def test_streamed_body_without_content_length_is_bounded(tmp_path):
    client, db = make(tmp_path, replace(BASE, max_body_bytes=256))

    def chunks():
        yield b'{"impl":"buggy","pad":"'
        for _ in range(50):
            yield b"a" * 100
        yield b'"}'

    resp = client.post(SCENARIO_URL, content=chunks(), headers=HDR)  # chunked transfer
    assert_safe_error(resp, 413, "request_too_large", db)
    assert not db.exists() or _execution_count(db) == 0


# --- rate limit -------------------------------------------------------------------


def test_rate_limit_rejects_excess_with_retry_after_then_recovers(tmp_path):
    client, db = make(tmp_path, replace(BASE, write_requests=3, window_seconds=1.5))
    assert [post(client).status_code for _ in range(3)] == [200, 200, 200]
    resp = post(client)
    assert_safe_error(resp, 429, "rate_limited", db)
    assert int(resp.headers["retry-after"]) >= 1
    assert_retry_after_exposed(resp)
    assert _execution_count(db) == 3  # the rejected request ran nothing
    assert client.get("/health").status_code == 200  # health is exempt
    time.sleep(1.7)
    assert post(client).status_code == 200  # recovered after the window


def test_forwarded_for_is_ignored_unless_proxy_is_trusted(tmp_path):
    client, _ = make(tmp_path, replace(BASE, write_requests=2))
    codes = [
        client.post(
            SCENARIO_URL, json={"impl": "buggy"}, headers={"X-Forwarded-For": f"10.0.0.{i}"}
        ).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 429]  # rotating the header does not buy new budget


def test_client_key_trusted_proxy_rules():
    def scope(peer, xff):
        return {"client": (peer, 1), "headers": [(b"x-forwarded-for", xff.encode())]}

    assert client_key(scope("1.2.3.4", "9.9.9.9")) == "1.2.3.4"
    assert client_key(scope("1.2.3.4", "9.9.9.9"), {"5.5.5.5"}) == "1.2.3.4"
    assert client_key(scope("5.5.5.5", "9.9.9.9, 7.7.7.7"), {"5.5.5.5"}) == "7.7.7.7"
    assert client_key(scope("5.5.5.5", "evil"), {"5.5.5.5"}) == "5.5.5.5"
    assert client_key({"headers": []}) == "unknown"


def test_limiter_table_is_bounded_and_fails_closed():
    now = [0.0]
    lim = SlidingWindowLimiter(5, 10.0, max_keys=3, clock=lambda: now[0])
    assert all(lim.check(f"c{i}") is None for i in range(3))
    assert lim.check("new") is not None and len(lim) == 3  # full: new client refused
    assert lim.check("c0") is None  # tracked client unaffected
    now[0] = 11.0  # everything expired: table purges and admits again
    assert lim.check("new") is None and len(lim) <= 3


@settings(max_examples=50, deadline=None)
@given(
    max_hits=st.integers(1, 5),
    keys=st.lists(st.integers(0, 20), min_size=1, max_size=100),
    max_keys=st.integers(1, 8),
)
def test_limiter_never_exceeds_bounds(max_hits, keys, max_keys):
    now = [0.0]
    lim = SlidingWindowLimiter(max_hits, 1000.0, max_keys=max_keys, clock=lambda: now[0])
    allowed: dict[int, int] = {}
    for k in keys:
        now[0] += 0.001
        if lim.check(str(k)) is None:
            allowed[k] = allowed.get(k, 0) + 1
    assert len(lim) <= max_keys
    assert all(n <= max_hits for n in allowed.values())


# --- concurrency ------------------------------------------------------------------


def test_simultaneous_runs_are_bounded_excess_rejected_then_recovery(tmp_path, gate):
    client, db = make(tmp_path, replace(BASE, max_concurrent_runs=2))
    app = client.app

    def go(_):
        with TestClient(app, raise_server_exceptions=False) as c:
            return post(c)

    with ThreadPoolExecutor(max_workers=6) as pool:
        first = [pool.submit(go, i) for i in range(2)]
        wait_for(lambda: gate["inside"] == 2)  # both slots are held
        extra = [pool.submit(go, i) for i in range(4)]
        rejected = [f.result(timeout=30) for f in extra]  # refused immediately, not queued
        for resp in rejected:
            assert_safe_error(resp, 503, "at_capacity", db)
            assert int(resp.headers["retry-after"]) >= 1
            assert_retry_after_exposed(resp)
        gate["release"].set()
        done = [f.result(timeout=60) for f in first]
    assert [r.status_code for r in done] == [200, 200]
    assert gate["peak"] == 2  # never more than the bound ran at once
    assert len({r.json()["execution_id"] for r in done}) == 2
    assert post(client).status_code == 200  # recovered: slots were released
    assert _execution_count(db) == 3


def test_slot_is_released_when_a_run_fails_and_service_recovers(tmp_path, monkeypatch):
    client, db = make(tmp_path, replace(BASE, max_concurrent_runs=1))

    def boom(*a, **k):
        raise RuntimeError("secret-path /tmp/x.sqlite3 Traceback")

    monkeypatch.setattr(scenarios_router, "run_single_implementation", boom)
    for _ in range(3):  # would be 503 at_capacity if the slot leaked
        assert_safe_error(post(client), 500, "internal_error", db)
    monkeypatch.setattr(scenarios_router, "run_single_implementation", REAL_RUN)
    assert post(client).status_code == 200


# --- retained-run cap -------------------------------------------------------------


def test_storage_cap_refuses_new_runs_without_evicting_evidence(tmp_path):
    client, db = make(tmp_path, replace(BASE, max_retained_runs=2))
    ids = [post(client).json()["execution_id"] for _ in range(2)]
    resp = post(client)
    assert_safe_error(resp, 503, "demo_storage_full", db)
    assert "retry-after" not in resp.headers  # not transient: do not invite retries
    assert _execution_count(db) == 2  # nothing evicted, nothing added
    for xid in ids:  # existing evidence is still readable
        assert client.get(f"/executions/{xid}/verdict").status_code == 200


# --- CORS on every rejection ------------------------------------------------------


def test_cors_headers_on_429_503_413_500(tmp_path, monkeypatch):
    sub = lambda name: (tmp_path / name).mkdir() or tmp_path / name  # noqa: E731
    client, db = make(sub("full"), replace(BASE, max_retained_runs=1, max_body_bytes=300))
    assert post(client).status_code == 200
    assert_safe_error(post(client), 503, "demo_storage_full", db)
    big = client.post(SCENARIO_URL, content=b"{" + b" " * 400 + b"}", headers=HDR)
    assert_safe_error(big, 413, "request_too_large", db)
    limited, db3 = make(sub("limited"), replace(BASE, write_requests=1))
    post(limited)
    assert_safe_error(post(limited), 429, "rate_limited", db3)
    monkeypatch.setattr(scenarios_router, "run_single_implementation", lambda *a, **k: 1 / 0)
    broken, db2 = make(sub("broken"))
    assert_safe_error(post(broken), 500, "internal_error", db2)


def test_disallowed_origin_gets_no_cors_header_on_errors(tmp_path):
    client, _ = make(tmp_path, replace(BASE, write_requests=1))
    post(client)
    resp = client.post(
        SCENARIO_URL, json={"impl": "buggy"}, headers={"Origin": "http://evil.example"}
    )
    assert resp.status_code == 429
    assert "access-control-allow-origin" not in resp.headers


# --- defaults and configuration ---------------------------------------------------


def test_limits_are_on_by_default(monkeypatch):
    monkeypatch.delenv(ENV_LIMITS, raising=False)
    limits = create_app().state.settings.limits
    assert limits.fixture_only and limits.sweep_enabled
    for value in (
        limits.write_requests,
        limits.read_requests,
        limits.max_concurrent_runs,
        limits.max_body_bytes,
        limits.max_retained_runs,
    ):
        assert value is not None and value > 0
    assert not limits.trusted_proxies


def test_unlimited_is_explicit_and_unknown_profile_fails(monkeypatch):
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    assert create_app().state.settings.limits.max_concurrent_runs is None
    monkeypatch.setenv(ENV_LIMITS, "off-ish")
    with pytest.raises(ValueError):
        create_app()


def test_production_busy_timeout_is_not_loosened():
    src = (Path(__file__).resolve().parents[1] / "hauntgraph/store/repository.py").read_text()
    assert "PRAGMA busy_timeout = 5000" in src


# --- stale report DB sweep --------------------------------------------------------


def test_sweep_removes_only_stale_run_files_under_reports_root(tmp_path, monkeypatch):
    monkeypatch.delenv("HAUNTGRAPH_REPORTS_ROOT", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    root = reports_root()
    assert root == tmp_path / "hauntgraph" / "reports"
    root.mkdir(parents=True)
    old = "11111111-1111-4111-8111-111111111111.sqlite3"
    young = "22222222-2222-4222-8222-222222222222.sqlite3"
    journal = old + "-journal"
    other = root / "notes.txt"
    outside = tmp_path / "hauntgraph" / "api" / "evidence_keep.sqlite3"
    outside.parent.mkdir(parents=True)
    victim = tmp_path / "victim.sqlite3"
    victim.write_text("x")
    link = root / "33333333-3333-4333-8333-333333333333.sqlite3"
    link.symlink_to(victim)
    for p in (root / old, root / young, root / journal, other, outside):
        p.write_text("x")
    long_ago = time.time() - 3600
    for p in (root / old, root / journal, other, outside, link):
        os.utime(p, (long_ago, long_ago), follow_symlinks=False)
    assert sweep_stale_report_dbs(600) == 2
    assert {p.name for p in root.iterdir()} == {young, "notes.txt", link.name}
    assert outside.exists() and victim.exists()  # nothing outside / behind a link


def test_sweep_is_noop_without_reports_root(tmp_path, monkeypatch):
    monkeypatch.delenv("HAUNTGRAPH_REPORTS_ROOT", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert sweep_stale_report_dbs(0) == 0
    assert not (tmp_path / "hauntgraph").exists()  # sweeping creates nothing


def test_runs_trigger_throttled_sweep_and_leave_no_report_dbs(tmp_path, monkeypatch):
    monkeypatch.delenv("HAUNTGRAPH_REPORTS_ROOT", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    stale = reports_root() / "44444444-4444-4444-8444-444444444444.sqlite3"
    stale.parent.mkdir(parents=True)
    stale.write_text("x")
    long_ago = time.time() - 3600
    os.utime(stale, (long_ago, long_ago))
    client, _ = make(tmp_path, replace(BASE, sweep_enabled=True, stale_report_seconds=600))
    assert post(client).status_code == 200
    assert not stale.exists()  # stale leftover was cleaned by the run's sweep
    assert list(reports_root().iterdir()) == []  # and the run removed its own report DB


def test_public_demo_zz_runs_left_no_report_dbs_in_system_temp():
    assert reports_listing() == set()
