"""Task 11.2: API requests that fail midway (real app, real file-backed Evidence_Store).

``POST /scenarios/phantom_success/run`` writes in stages (execution, manifest, tool
invocations, claim, checker observations, verdict/alignment/findings). These tests inject a
fault at one well-defined seam per test and then check, over HTTP and directly in the
store: the status code and error shape, that nothing leaks (paths, tracebacks, MAC, fault
message), that the store holds no half-evaluated record that would make the GET endpoints
disagree with each other, that the isolated report DB was torn down, and that the next run
is unaffected.

Seams: ``IndependentChecker.check`` / ``single_run.evaluate_and_persist`` (raise before
delegating, so no verdict logic is replaced), ``RunReportDB.create`` (as the existing 409
test does), a real SQLite trigger on ``verification_finding`` (fires inside the real
``evaluate_and_persist``), and a read-only database file.

Unhandled exceptions surface as the app's catch-all JSON 500
(``{"error": {"code": "internal_error", ...}}``); the tests pin that shape and its lack of
leakage. Complements ``test_api_scenarios``
(happy paths, 409 on report-DB failure, concurrent runs only) without repeating them.
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.faultlab import checker as checker_module
from hauntgraph.orchestration import single_run

from tests.api_support import SCENARIO_URL, assert_no_secrets, run
from tests.edge_support import (
    exec_sql,
    fk_violations,
    no_leaks,  # noqa: F401  (fixture)
    reports_listing,
)

pytestmark = pytest.mark.usefixtures("no_leaks")

_TABLES = (
    "execution",
    "run_manifest",
    "execution_claim",
    "tool_invocation",
    "observation",
    "outcome_verdict",
    "claim_alignment",
    "verification_finding",
)
_EXPECTED_ALIGNMENT = {
    "VERIFIED": "MATCH",
    "VIOLATION": "OVERCLAIM",
    "PENDING": "NOT_ASSESSABLE",
    "INCONCLUSIVE": "NOT_ASSESSABLE",
}
_LEAK_MARKERS = (
    "Traceback",
    "RuntimeError",
    "sqlite3",
    "provenance",
    "hmac",
    ".sqlite3",
    "injected",
)


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    app = create_app(db_path=db)
    # raise_server_exceptions=False: an unhandled error must come back as a real HTTP 500.
    return TestClient(app, raise_server_exceptions=False), db


def _counts(db) -> dict[str, int]:
    conn = sqlite3.connect(db)
    try:
        return {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in _TABLES
        }  # noqa: S608
    finally:
        conn.close()


def _execution_ids(db) -> list[str]:
    conn = sqlite3.connect(db)
    try:
        return [r[0] for r in conn.execute("SELECT id FROM execution ORDER BY rowid")]
    finally:
        conn.close()


def _assert_generic_500(resp, db) -> None:
    assert resp.status_code == 500
    assert resp.json() == {
        "error": {"code": "internal_error", "message": "an internal error occurred"}
    }  # fixed generic body, no detail
    for marker in (*_LEAK_MARKERS, str(db), db.name, "/hauntgraph/"):
        assert marker not in resp.text, marker


def _verdict_state(client, xid):
    resp = client.get(f"/executions/{xid}/verdict")
    assert resp.status_code == 200
    body = resp.json()
    cv, ca = body["current_verdict"], body["current_alignment"]
    return (cv and cv["verdict"]), (ca and ca["alignment"]), body


# -- faults between the staged writes ----------------------------------------


@pytest.mark.parametrize(
    ("seam", "observations_written"),
    [("checker", 0), ("evaluate", 2)],  # buggy+fault: provisional then authoritative read
    ids=["checker-raises", "evaluate-raises-after-checker"],
)
def test_run_failing_midway_returns_generic_500_and_leaves_a_readable_unevaluated_execution(
    env, monkeypatch, seam, observations_written
) -> None:
    """The failed run leaves its execution, manifest, claim and tool rows (and checker
    observations when the checker ran) but NO verdict/alignment/finding: GET /verdict is
    the documented 200 empty state, GET /evidence is consistent with the store, the
    isolated report DB is gone, earlier runs are untouched and a later run succeeds."""
    client, db = env
    earlier = run(client, "corrected")["execution_id"]
    before_ids, before_counts = _execution_ids(db), _counts(db)
    reports_before = reports_listing()

    boom = RuntimeError(f"fault at {seam} in {db} with provenance_mac=deadbeef")

    def raise_boom(*_a, **_k):
        raise boom

    with monkeypatch.context() as m:
        if seam == "checker":
            m.setattr(checker_module.IndependentChecker, "check", raise_boom)
        else:
            m.setattr(single_run, "evaluate_and_persist", raise_boom)
        resp = client.post(SCENARIO_URL, json={"impl": "buggy", "fault": "on", "seed": 7})
    _assert_generic_500(resp, db)
    assert reports_listing() == reports_before  # report DB torn down despite the failure

    (orphan,) = [i for i in _execution_ids(db) if i not in before_ids]
    after = _counts(db)
    delta = {t: after[t] - before_counts[t] for t in _TABLES}
    assert delta["execution"] == delta["run_manifest"] == delta["execution_claim"] == 1
    assert delta["tool_invocation"] >= 1
    assert delta["observation"] == observations_written
    assert (delta["outcome_verdict"], delta["claim_alignment"], delta["verification_finding"]) == (
        0,
        0,
        0,
    )

    verdict, alignment, body = _verdict_state(client, orphan)
    assert (verdict, alignment) == (None, None)
    assert body["evaluation_history"] == [] and body["alignment_history"] == []
    assert client.get(f"/executions/{orphan}").status_code == 200
    assert client.get(f"/executions/{orphan}/manifest").status_code == 200
    evidence = client.get(f"/executions/{orphan}/evidence").json()
    assert len(evidence["claims"]) == 1 and evidence["findings"] == []
    assert len(evidence["tool_invocations"]) == delta["tool_invocation"]
    assert len(evidence["observations"]) == delta["observation"]
    assert_no_secrets([body, evidence], db)

    ok = run(client, "buggy")  # the failure left no state that breaks the next run
    assert _verdict_state(client, ok["execution_id"])[:2] == ("VIOLATION", "OVERCLAIM")
    assert _verdict_state(client, earlier)[:2] == ("VERIFIED", "MATCH")
    assert _verdict_state(client, orphan)[:2] == (None, None)


def test_finding_insert_failure_rolls_back_the_whole_evaluation_and_stays_consistent(
    env,
) -> None:
    """A REAL fault inside evaluate_and_persist: a trigger aborts the finding insert. The
    evaluation is persisted atomically, so the verdict and alignment rows roll back with it.
    The API answers a generic 500; the store holds NO verdict/alignment/finding for the run
    (the documented empty state, no dangling reference) and the GET endpoints stay mutually
    consistent; with the fault cleared the next run is normal."""
    client, db = env
    run(client, "corrected")  # creates the database file and the shared contract
    exec_sql(
        str(db),
        "CREATE TRIGGER boom BEFORE INSERT ON verification_finding "
        "BEGIN SELECT RAISE(ABORT, 'injected failure /secret/path'); END;",
    )
    before_ids, before_counts = _execution_ids(db), _counts(db)
    resp = client.post(SCENARIO_URL, json={"impl": "buggy"})
    _assert_generic_500(resp, db)
    assert "secret" not in resp.text
    (orphan,) = [i for i in _execution_ids(db) if i not in before_ids]
    after = _counts(db)
    assert after["outcome_verdict"] == before_counts["outcome_verdict"]
    assert after["claim_alignment"] == before_counts["claim_alignment"]
    assert after["verification_finding"] == before_counts["verification_finding"]
    assert fk_violations(str(db)) == []
    verdict, alignment, body = _verdict_state(client, orphan)
    assert (verdict, alignment) == (None, None)  # empty, never half-written
    assert body["evaluation_history"] == [] and body["alignment_history"] == []
    assert body["execution_findings"] == []
    evidence = client.get(f"/executions/{orphan}/evidence").json()
    assert evidence["findings"] == [] and len(evidence["observations"]) >= 1
    assert_no_secrets([body, evidence], db)
    exec_sql(str(db), "DROP TRIGGER boom")
    fresh = run(client, "buggy")
    assert _verdict_state(client, fresh["execution_id"])[:2] == ("VIOLATION", "OVERCLAIM")
