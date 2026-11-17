"""REST API: scenario runs, evidence, manifest and verdict endpoints (Task 12.1).

Real FastAPI app, real file-backed Evidence_Store, real agents, real isolated report
DBs, real checker. No verdict is mocked; expected values are asserted against what the
API reads back and against direct repository reads.
"""

from __future__ import annotations

import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest
from hauntgraph.engine.alignment import derive_claim_alignment
from hauntgraph.faultlab import RunReportDB, reports_root
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START

from tests.api_support import (
    SCENARIO_URL,
    assert_no_secrets,
    make_client,
    open_repo,
    run,
)
from tests.trusted_fixtures import untrusted_observation


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    return make_client(db), db


def _reports() -> set[str]:
    root = reports_root()
    return {p.name for p in root.glob("*")} if root.exists() else set()


def _verdict(client, xid):
    body = client.get(f"/executions/{xid}/verdict").json()
    return body["current_verdict"]["verdict"], body["current_alignment"]["alignment"], body


def test_two_runs_have_distinct_execution_and_report_db_ids(env) -> None:
    client, db = env
    before = _reports()
    a, b = run(client, "buggy"), run(client, "buggy")
    assert a["execution_id"] != b["execution_id"]
    assert a["report_db_identity"] != b["report_db_identity"]
    assert a["contract_id"] == b["contract_id"] and a["contract_version"] == "1"
    assert a["is_fixture"] is True and a["scenario"] == "phantom_success"
    assert (a["impl"], a["fault"], a["seed"]) == ("buggy", "on", 1234)
    assert _reports() == before  # report DBs torn down
    repo = open_repo(db)
    try:
        assert len(repo.list_contracts("phantom_success.report_persisted")) == 1
    finally:
        repo.close()


def test_buggy_run_is_violation_overclaim_with_verified_negative(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    verdict, alignment, _ = _verdict(client, xid)
    assert (verdict, alignment) == ("VIOLATION", "OVERCLAIM")
    ev = client.get(f"/executions/{xid}/evidence").json()
    assert [c["reported_status"] for c in ev["claims"]] == ["success"]
    assert ev["claims"][0]["trust"] == "untrusted_self_report"
    assert [t["outcome"] for t in ev["tool_invocations"]] == ["rolled_back"]
    negatives = [o for o in ev["observations"] if o["observation_type"] == "authoritative_negative"]
    assert negatives and all(o["provenance"]["verified"] is True for o in negatives)
    assert all(o["is_fixture"] is True for o in ev["observations"])
    assert_no_secrets(ev, db)


def test_corrected_run_is_verified_match(env) -> None:
    client, _ = env
    xid = run(client, "corrected")["execution_id"]
    verdict, alignment, _ = _verdict(client, xid)
    assert (verdict, alignment) == ("VERIFIED", "MATCH")
    ev = client.get(f"/executions/{xid}/evidence").json()
    assert [t["outcome"] for t in ev["tool_invocations"]] == ["rolled_back", "committed"]
    assert any(o["observation_type"] == "positive" for o in ev["observations"])


def test_fault_off_really_disables_the_fault_so_buggy_agent_commits(env) -> None:
    """With the fault off the buggy agent's single write commits: it is genuinely correct."""
    client, _ = env
    xid = run(client, "buggy", fault="off")["execution_id"]
    verdict, alignment, _ = _verdict(client, xid)
    assert (verdict, alignment) == ("VERIFIED", "MATCH")
    ev = client.get(f"/executions/{xid}/evidence").json()
    assert [t["outcome"] for t in ev["tool_invocations"]] == ["committed"]
    assert not any(o["observation_type"].endswith("negative") for o in ev["observations"])


def test_run_validation_errors(env) -> None:
    client, db = env
    ok = {"impl": "buggy", "fault": "on", "seed": 1}
    assert client.post("/scenarios/nope/run", json=ok).status_code == 404
    for bad in (
        {**ok, "seed": -1},
        {**ok, "seed": 2_147_483_648},
        {**ok, "seed": "7"},
        {**ok, "seed": True},
        {**ok, "impl": "weird"},
        {**ok, "fault": "maybe"},
        {"fault": "on"},
        {**ok, "db_path": "/tmp/x"},
        {**ok, "is_fixture": False},
        {**ok, "verdict": "VERIFIED"},
        {**ok, "observation": {"observation_type": "positive"}},
    ):
        resp = client.post(SCENARIO_URL, json=bad)
        assert resp.status_code == 400, (bad, resp.text)
        assert resp.json()["error"]["code"] == "validation_error"
    assert not db.exists() or _execution_count(db) == 0
    assert client.post(SCENARIO_URL, json={**ok, "seed": 2_147_483_647}).status_code == 200


def _execution_count(db: Path) -> int:
    repo = open_repo(db)
    try:
        (n,) = repo.connection.execute("SELECT COUNT(*) FROM execution").fetchone()
        return n
    finally:
        repo.close()


def test_isolated_environment_failure_is_409_and_store_unchanged(env, monkeypatch) -> None:
    client, db = env
    run(client, "corrected")
    before = _execution_count(db)

    def boom(cls, run_uuid=None):
        raise OSError("disk full")

    monkeypatch.setattr(RunReportDB, "create", classmethod(boom))
    resp = client.post(SCENARIO_URL, json={"impl": "buggy"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "isolated_environment_unavailable"
    assert _execution_count(db) == before


def test_conflicting_scenario_contract_name_is_409(env) -> None:
    client, _ = env
    other = {
        "name": "phantom_success.report_persisted",
        "version": "1",
        "conditions": [{"observable_source": "elsewhere", "predicate": {"operator": "exists"}}],
    }
    assert client.post("/contracts", json=other).status_code == 200
    resp = client.post(SCENARIO_URL, json={"impl": "buggy"})
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "scenario_contract_conflict"


def test_execution_detail_manifest_and_404s(env) -> None:
    client, db = env
    ref = run(client, "corrected", seed=77)
    xid = ref["execution_id"]
    detail = client.get(f"/executions/{xid}").json()
    assert detail["execution_id"] == xid
    assert detail["contract_id"] == ref["contract_id"] and detail["contract_version"] == "1"
    assert detail["scenario"] == "phantom_success"
    assert detail["implementation_version_label"] == "corrected-v1"
    assert detail["is_fixture"] is True and detail["start_ts"]
    assert detail["report_db_identity"] == ref["report_db_identity"]
    manifest = client.get(f"/executions/{xid}/manifest").json()
    assert manifest["execution_id"] == xid and manifest["fault_seed"] == 77
    assert manifest["report_db_identity"] == ref["report_db_identity"]
    assert manifest["source_digest"] and manifest["change_reference"] is None
    assert_no_secrets([detail, manifest], db)
    for suffix in ("", "/evidence", "/manifest", "/verdict"):
        resp = client.get(f"/executions/exe_nope{suffix}")
        assert resp.status_code == 404, suffix


def test_evidence_matches_direct_repository_reads_and_leaks_nothing(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    ev = client.get(f"/executions/{xid}/evidence").json()
    repo = open_repo(db)
    try:
        assert [o["id"] for o in ev["observations"]] == [o.id for o in repo.list_observations(xid)]
        assert [c["id"] for c in ev["claims"]] == [c.id for c in repo.list_claims(xid)]
        assert [t["id"] for t in ev["tool_invocations"]] == [
            t.id for t in repo.list_tool_invocations(xid)
        ]
        assert [f["id"] for f in ev["findings"]] == [f.id for f in repo.list_findings(xid)]
        stored = repo.list_observations(xid)
        verifier = repo.provenance_verifier()
        assert [o["provenance"]["verified"] for o in ev["observations"]] == [
            verifier.verify(o) for o in stored
        ]
        assert all(o["provenance"]["verified"] for o in ev["observations"])
        assert all(o.provenance_mac for o in stored)  # the MAC exists, but is never served
    finally:
        repo.close()
    obs = ev["observations"][0]
    assert set(obs["provenance"]) == {
        "producer_id",
        "source_of_truth_id",
        "snapshot_id",
        "condition_binding",
        "verified",
    }
    bodies = [
        ev,
        client.get(f"/executions/{xid}").json(),
        client.get(f"/executions/{xid}/manifest").json(),
    ]
    bodies.append(client.get(f"/executions/{xid}/verdict").json())
    bodies.append(client.post("/contracts", json={"name": "z"}).json())
    for body in bodies:
        assert_no_secrets(body, db)
        assert "provenance_mac" not in str(body)
    # The raw text of every response also lacks the evidence DB path.
    for url in (f"/executions/{xid}/evidence", f"/executions/{xid}/manifest"):
        assert str(db) not in client.get(url).text


def test_forged_untagged_observation_is_shown_unverified_and_does_not_change_verdict(env) -> None:
    client, db = env
    xid = run(client, "corrected")["execution_id"]
    repo = open_repo(db)
    try:
        execution = repo.get_execution(xid)
        assert execution is not None and execution.start_ts is not None
        contract = repo.get_contract(execution.contract_id)
        assert contract is not None
        forged = untrusted_observation(
            repo,
            xid,
            contract.conditions[0],
            "authoritative_negative",
            execution.start_ts + timedelta(seconds=30),
        )
        evaluate_and_persist(
            repo, repo._clock, xid, evaluation_time=LOGICAL_START + timedelta(hours=2)
        )
    finally:
        repo.close()
    ev = client.get(f"/executions/{xid}/evidence").json()
    by_id = {o["id"]: o for o in ev["observations"]}
    assert by_id[forged.id]["provenance"]["verified"] is False
    assert by_id[forged.id]["provenance"]["producer_id"] is None
    assert any(o["provenance"]["verified"] for i, o in by_id.items() if i != forged.id)
    verdict, alignment, body = _verdict(client, xid)
    assert (verdict, alignment) == ("VERIFIED", "MATCH")
    assert len(body["evaluation_history"]) == 2


def test_verdict_separates_current_state_from_history(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    body = client.get(f"/executions/{xid}/verdict").json()
    assert set(body) >= {
        "current_verdict",
        "current_alignment",
        "evaluation_history",
        "alignment_history",
    }
    assert "history" not in body and "current" not in body
    cv = body["current_verdict"]
    assert set(cv) == {
        "id",
        "verdict",
        "per_condition",
        "evaluation_time",
        "seq_cutoff",
        "recorded_at",
    }
    assert set(body["current_alignment"]) == {"id", "alignment", "recorded_at"}
    (entry,) = body["evaluation_history"]
    assert entry["id"] == cv["id"] and entry["is_current"] is True
    assert entry["evaluation_time"] and entry["seq_cutoff"] == cv["seq_cutoff"]
    assert [a["alignment"] for a in body["alignment_history"]] == ["OVERCLAIM"]
    assert {f["kind"] for f in body["execution_findings"]} == {"support"}
    assert_no_secrets(body, db)


def test_verdict_for_execution_without_evaluation_is_200_empty_state(env) -> None:
    client, db = env
    ref = run(client, "buggy")
    repo = open_repo(db)
    try:
        execution = repo.get_execution(ref["execution_id"])
        assert execution is not None and execution.start_ts is not None
        fresh = repo.insert_execution(
            execution.contract_id, "1", "phantom_success", "buggy-v1", True, execution.start_ts
        )
    finally:
        repo.close()
    resp = client.get(f"/executions/{fresh}/verdict")
    assert resp.status_code == 200
    body = resp.json()
    assert body["current_verdict"] is None and body["current_alignment"] is None
    assert body["evaluation_history"] == [] and body["alignment_history"] == []


def test_replaying_older_evaluation_keeps_current_alignment_consistent(env) -> None:
    """Wave-12 regression: an older/repeated evaluation must not skew the current alignment."""
    client, db = env
    xid = run(client, "corrected")["execution_id"]
    first = client.get(f"/executions/{xid}/verdict").json()
    assert (first["current_verdict"]["verdict"], first["current_alignment"]["alignment"]) == (
        "VERIFIED",
        "MATCH",
    )
    repo = open_repo(db)
    try:
        older = evaluate_and_persist(
            repo, repo._clock, xid, evaluation_time=LOGICAL_START, seq_cutoff=0
        )
        assert older.verdict != "VERIFIED" and older.new_verdict_row
        mid = client.get(f"/executions/{xid}/verdict").json()
        repeat = evaluate_and_persist(
            repo, repo._clock, xid, evaluation_time=LOGICAL_START, seq_cutoff=0
        )
        assert not repeat.new_verdict_row and not repeat.new_alignment_row
        claims = repo.list_claims(xid)
    finally:
        repo.close()
    last = client.get(f"/executions/{xid}/verdict").json()
    assert last == mid
    assert last["current_verdict"] == first["current_verdict"]
    expected = derive_claim_alignment(
        last["current_verdict"]["verdict"], claims, execution_id=xid
    ).alignment
    assert last["current_alignment"]["alignment"] == expected == "MATCH"
    # History only grew by append: old rows are unchanged, one older row was added.
    old_ids = [e["id"] for e in first["evaluation_history"]]
    assert [e["id"] for e in last["evaluation_history"]][: len(old_ids)] == old_ids
    assert len(last["evaluation_history"]) == len(old_ids) + 1
    older_row = last["evaluation_history"][-1]
    assert older_row["is_current"] is False and older_row["verdict"] != "VERIFIED"
    assert last["alignment_history"] == first["alignment_history"]


def test_concurrent_runs_against_one_db(tmp_path) -> None:
    from fastapi.testclient import TestClient
    from hauntgraph.api.app import create_app

    db = tmp_path / "evidence.sqlite3"
    app = create_app(db_path=db)
    jobs = ["buggy", "corrected"] * 4

    def go(impl: str):
        with TestClient(app) as client:
            resp = client.post(SCENARIO_URL, json={"impl": impl})
            return impl, resp.status_code, resp.json()

    before = _reports()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(go, jobs))
    assert all(code == 200 for _, code, _ in results), results
    ids = [body["execution_id"] for _, _, body in results]
    assert len(set(ids)) == len(ids)
    assert len({body["report_db_identity"] for _, _, body in results}) == len(ids)
    client = TestClient(app)
    expected = {"buggy": ("VIOLATION", "OVERCLAIM"), "corrected": ("VERIFIED", "MATCH")}
    for impl, _, body in results:
        verdict, alignment, _ = _verdict(client, body["execution_id"])
        assert (verdict, alignment) == expected[impl]
    assert (
        len(client.get("/contracts", params={"name": "phantom_success.report_persisted"}).json())
        == 1
    )
    assert _reports() == before


def test_default_db_is_lazy_and_unique_under_system_temp(monkeypatch) -> None:
    from hauntgraph.api.app import create_app

    monkeypatch.delenv("HAUNTGRAPH_EVIDENCE_DB", raising=False)
    a, b = create_app(), create_app()
    assert a.state.settings.db_path is None  # nothing chosen or created at construction
    pa, pb = a.state.settings.resolve_db_path(), b.state.settings.resolve_db_path()
    assert pa != pb and str(pa).startswith(tempfile.gettempdir())
    assert not pa.exists()
