"""REST API: ``/executions/{id}/graph`` and ``/events`` (Task 12.2).

Real FastAPI app, real file-backed store, real scenario runs. Expected ids and
references are read straight from the repository / SQL, never from the API.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.schemas import EventsView, GraphView
from hauntgraph.api.views import ALLOWED_EDGE_TRIPLES
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.models.evidence import ExecutionClaim, ToolInvocation
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START

from tests.api_support import (
    FORBIDDEN_KEYS,
    SCENARIO_URL,
    assert_no_secrets,
    make_client,
    open_repo,
    run,
)
from tests.trusted_fixtures import untrusted_observation

ROLE_BY_KIND = {
    "execution": "source",
    "manifest": "source",
    "contract_condition": "source",
    "claim": "reported_claim",
    "tool_invocation": "agent_tool_event",
    "observation": "independent_observation",
    "finding": "derived_finding",
    "verdict": "derived_verdict",
    "alignment": "derived_alignment",
}
TABLE_BY_KIND = {
    "claim": "execution_claim",
    "tool_invocation": "tool_invocation",
    "observation": "observation",
    "finding": "verification_finding",
    "verdict": "outcome_verdict",
    "alignment": "claim_alignment",
}


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    return make_client(db), db


def _graph(client, xid, **params):
    resp = client.get(f"/executions/{xid}/graph", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _events(client, xid, **params):
    resp = client.get(f"/executions/{xid}/events", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _t(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _ulid(record_id: str) -> str:
    return record_id.partition("_")[2]


def _expected_ids(repo, xid) -> set[str]:
    row = repo.get_execution(xid)
    ids = {xid, repo.get_manifest(xid).id}
    ids |= {c.id for c in repo.get_contract(row.contract_id).conditions}
    ids |= {c.id for c in repo.list_claims(xid)}
    ids |= {t.id for t in repo.list_tool_invocations(xid)}
    ids |= {o.id for o in repo.list_observations(xid)}
    ids |= {f.id for f in repo.list_findings(xid)}
    ids |= {v.id for v in VerdictHistoryWriter(repo.connection).history(xid)}
    ids |= {a.id for a in repo.list_alignments(xid)}
    return ids


def _assert_graph_invariants(graph: dict) -> None:
    nodes = {n["id"]: n for n in graph["nodes"]}
    assert len(nodes) == len(graph["nodes"]), "node ids must be unique"
    edge_ids = [e["id"] for e in graph["edges"]]
    assert len(set(edge_ids)) == len(edge_ids)
    for n in graph["nodes"]:
        assert n["evidence_role"] == ROLE_BY_KIND[n["kind"]]
    for e in graph["edges"]:
        assert e["source"] in nodes and e["target"] in nodes, f"dangling edge {e['id']}"
        assert e["id"] == f"edge:{e['relation']}:{e['source']}->{e['target']}"
        assert e["basis"] == "stored_reference" and e["basis_detail"]
        triple = (nodes[e["source"]]["kind"], nodes[e["target"]]["kind"], e["relation"])
        assert triple in ALLOWED_EDGE_TRIPLES, triple


def _assert_edges_true_in_store(repo, xid, graph: dict) -> None:
    conn = repo.connection
    kinds = {n["id"]: n["kind"] for n in graph["nodes"]}
    verdicts = {v.id: v for v in VerdictHistoryWriter(conn).history(xid)}
    execution = repo.get_execution(xid)
    for e in graph["edges"]:
        s, t, detail = e["source"], e["target"], e["basis_detail"]
        if detail == "finding_observation":
            row = conn.execute(
                "SELECT 1 FROM finding_observation WHERE finding_id=? AND observation_id=?", (s, t)
            ).fetchone()
            assert row is not None, e
        elif detail == "observation.condition_id":
            got = conn.execute("SELECT condition_id FROM observation WHERE id=?", (s,)).fetchone()
            assert got[0] == t, e
        elif detail == "verification_finding.condition_id":
            got = conn.execute(
                "SELECT condition_id FROM verification_finding WHERE id=?", (s,)
            ).fetchone()
            assert got[0] == t, e
        elif detail == "outcome_verdict.per_condition":
            assert t in verdicts[s].per_condition, e
        elif detail == "execution.contract_id":
            got = conn.execute(
                "SELECT contract_id FROM contract_condition WHERE id=?", (t,)
            ).fetchone()
            assert s == xid and got[0] == execution.contract_id, e
        elif detail == "run_manifest.execution_id":
            got = conn.execute("SELECT execution_id FROM run_manifest WHERE id=?", (t,)).fetchone()
            assert got[0] == s == xid, e
        else:
            table, column = detail.split(".")
            assert column == "execution_id" and table == TABLE_BY_KIND[kinds[t]], e
            got = conn.execute(
                f"SELECT execution_id FROM {table} WHERE id=?", (t,)
            ).fetchone()  # noqa: S608
            assert got[0] == s == xid, e


def test_unknown_execution_is_404_on_both(env) -> None:
    client, _ = env
    for path in ("graph", "events"):
        resp = client.get(f"/executions/exe_{'0' * 26}/{path}")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("impl", ["buggy", "corrected"])
@pytest.mark.parametrize("fault", ["on", "off"])
def test_graph_nodes_match_stored_records_and_edges_are_true(env, impl, fault) -> None:
    client, db = env
    xid = run(client, impl, fault=fault)["execution_id"]
    graph = _graph(client, xid)
    GraphView.model_validate(graph)
    repo = open_repo(db)
    try:
        assert {n["id"] for n in graph["nodes"]} == _expected_ids(repo, xid)
        _assert_graph_invariants(graph)
        _assert_edges_true_in_store(repo, xid, graph)
        # Every finding->observation join row has an edge (no stored reference is lost).
        joins = {(f.id, oid) for f in repo.list_findings(xid) for oid in f.observation_ids}
        got = {(e["source"], e["target"]) for e in graph["edges"] if e["relation"] == "cites"}
        assert got == joins
        cur = select_current(VerdictHistoryWriter(repo.connection).history(xid))
        assert graph["current"]["verdict_record_id"] == cur.id
    finally:
        repo.close()
    assert graph["schema_version"] == "hauntgraph.graph.v1"
    current_flags = [n["id"] for n in graph["nodes"] if n["is_current"] is True]
    assert sorted(current_flags) == sorted(
        [graph["current"]["verdict_record_id"], graph["current"]["alignment_record_id"]]
    )
    for n in graph["nodes"]:
        if n["kind"] not in ("verdict", "alignment"):
            assert n["is_current"] is None


def test_buggy_graph_shows_rollback_and_verified_negative(env) -> None:
    client, _ = env
    xid = run(client, "buggy")["execution_id"]
    nodes = _graph(client, xid)["nodes"]
    tools = [n for n in nodes if n["kind"] == "tool_invocation"]
    assert [t["data"]["outcome"] for t in tools] == ["rolled_back"]
    negatives = [n for n in nodes if n["data"].get("observation_type") == "authoritative_negative"]
    assert negatives and all(n["data"]["provenance_verified"] is True for n in negatives)
    claims = [n for n in nodes if n["kind"] == "claim"]
    assert claims and all(
        c["evidence_role"] == "reported_claim" and c["data"]["trust"] == "untrusted_self_report"
        for c in claims
    )
    assert not any(
        n["evidence_role"] == "independent_observation" for n in nodes if n["kind"] == "claim"
    )
    verdict = next(n for n in nodes if n["kind"] == "verdict")
    assert verdict["data"]["verdict"] == "VIOLATION" and verdict["is_current"] is True
    assert next(n for n in nodes if n["kind"] == "alignment")["data"]["alignment"] == "OVERCLAIM"


def test_corrected_graph_shows_rollback_then_commit_and_positive(env) -> None:
    client, _ = env
    xid = run(client, "corrected")["execution_id"]
    nodes = _graph(client, xid)["nodes"]
    tools = sorted(
        (n for n in nodes if n["kind"] == "tool_invocation"),
        key=lambda n: n["data"]["attempt_number"],
    )
    assert [t["data"]["outcome"] for t in tools] == ["rolled_back", "committed"]
    assert any(n["data"].get("observation_type") == "positive" for n in nodes)


def test_graph_never_has_unstored_causal_edges(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    kinds = {n["id"]: n["kind"] for n in _graph(client, xid)["nodes"]}
    forbidden = {
        ("tool_invocation", "claim"),
        ("claim", "observation"),
        ("claim", "tool_invocation"),
        ("verdict", "finding"),
        ("alignment", "verdict"),
        ("tool_invocation", "tool_invocation"),
    }
    seen = {(kinds[e["source"]], kinds[e["target"]]) for e in _graph(client, xid)["edges"]}
    assert not (seen & forbidden)
    assert all(
        (a, b, r) in ALLOWED_EDGE_TRIPLES
        for a, b, r in {
            (kinds[e["source"]], kinds[e["target"]], e["relation"])
            for e in _graph(client, xid)["edges"]
        }
    )
    assert not any(a == "alignment" or a == "claim" for a, _ in seen)


def test_responses_are_deterministic_and_sorted(env) -> None:
    client, _ = env
    xid = run(client, "buggy")["execution_id"]
    a, b = client.get(f"/executions/{xid}/graph").text, client.get(f"/executions/{xid}/graph").text
    assert a == b
    assert (
        client.get(f"/executions/{xid}/events").text == client.get(f"/executions/{xid}/events").text
    )
    order = [
        "execution", "manifest", "contract_condition", "claim", "tool_invocation",
        "observation", "finding", "verdict", "alignment",
    ]  # fmt: skip
    nodes = json.loads(a)["nodes"]
    keys = [(order.index(n["kind"]), n["id"]) for n in nodes]
    assert keys == sorted(keys)
    edge_ids = [e["id"] for e in json.loads(a)["edges"]]
    assert edge_ids == sorted(edge_ids)


def test_events_sorted_by_logical_time_then_ulid_with_flags(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    body = _events(client, xid)
    EventsView.model_validate(body)
    assert body["ordering"] == {
        "primary": "logical_time",
        "tie_break": "record_id (ULID)",
        "wall_clock_used": False,
    }
    events = body["events"]
    keys = [(_t(e["logical_time"]), _ulid(e["record_id"])) for e in events]
    assert keys == sorted(keys)
    assert len({_t(e["logical_time"]) for e in events}) < len(events), "scenario has tied times"
    repo = open_repo(db)
    try:
        assert {e["record_id"] for e in events} == _expected_ids(repo, xid) - {xid} - {
            c.id for c in repo.get_contract(repo.get_execution(xid).contract_id).conditions
        }
    finally:
        repo.close()
    basis = {e["kind"]: e["time_basis"] for e in events}
    assert basis == {
        "claim": "capture_ts",
        "tool_invocation": "capture_ts",
        "observation": "capture_ts",
        "manifest": "created_at",
        "finding": "recorded_at",
        "verdict": "evaluation_time",
        "alignment": "recorded_at",
    }
    assert body["current"] == _graph(client, xid)["current"]


def test_tie_break_uses_ulid_not_kind_prefix_or_insert_order(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    t = LOGICAL_START + timedelta(minutes=10)
    repo = open_repo(db)
    try:
        # Insert a claim FIRST then a tool invocation, both at the same logical time.
        # "clm_" sorts before "tli_" as a string, but the ULID (creation order) decides.
        tli = ToolInvocation(
            execution_id=xid, tool_name="late", attempt_number=9, outcome="failed",
            capture_ts=t, ingestion_seq=0, ingestion_ts=t,
        )  # fmt: skip
        claim = ExecutionClaim(
            execution_id=xid, reported_status="success", capture_ts=t, ingestion_seq=0,
            ingestion_ts=t,
        )  # fmt: skip
        repo.insert_tool_invocation(tli)
        repo.insert_claim(claim)
    finally:
        repo.close()
    tied = [
        e["record_id"]
        for e in _events(client, xid)["events"]
        if e["logical_time"].startswith("2025-01-01T12:10:00")
    ]
    assert set(tied) == {tli.id, claim.id}
    assert tied == sorted(tied, key=_ulid)
    assert tied == [tli.id, claim.id]  # tli ULID was minted first


def test_audit_ts_never_orders_events(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    early, late = LOGICAL_START + timedelta(minutes=20), LOGICAL_START + timedelta(minutes=21)
    wall_old, wall_new = LOGICAL_START - timedelta(days=900), LOGICAL_START + timedelta(days=900)
    repo = open_repo(db)
    try:
        # Logically earlier record gets the LATER wall-clock audit_ts.
        a = repo.insert_tool_invocation(ToolInvocation(
            execution_id=xid, tool_name="a", attempt_number=7, outcome="failed",
            capture_ts=early, ingestion_seq=0, ingestion_ts=early, audit_ts=wall_new,
        ))  # fmt: skip
        b = repo.insert_tool_invocation(ToolInvocation(
            execution_id=xid, tool_name="b", attempt_number=8, outcome="failed",
            capture_ts=late, ingestion_seq=0, ingestion_ts=late, audit_ts=wall_old,
        ))  # fmt: skip
    finally:
        repo.close()
    ids = [e["record_id"] for e in _events(client, xid)["events"]]
    assert ids.index(a.id) < ids.index(b.id)
    assert "audit_ts" not in client.get(f"/executions/{xid}/events").text


def test_untrusted_late_and_superseded_flags_are_shown_not_reordered(env) -> None:
    client, db = env
    xid = run(client, "corrected")["execution_id"]
    repo = open_repo(db)
    try:
        execution = repo.get_execution(xid)
        cond = repo.get_contract(execution.contract_id).conditions[0]
        forged = untrusted_observation(
            repo, xid, cond, "authoritative_negative",
            execution.start_ts + timedelta(seconds=30), timestamp_trusted=False,
        )  # fmt: skip
        # A genuine record that is later superseded; flags must follow stored status.
        victim = next(o for o in repo.list_observations(xid) if o.observation_type == "positive")
        repo.supersede_observation(victim.id)
    finally:
        repo.close()
    events = _events(client, xid)["events"]
    by_id = {e["record_id"]: e for e in events}
    f = by_id[forged.id]
    assert f["flags"] == {"untrusted_timestamp": True, "late_capture": True, "superseded": False}
    assert f["data"]["provenance_verified"] is False
    assert f["data"]["timestamp_trusted"] is False
    assert f["evidence_role"] == "independent_observation"
    assert by_id[victim.id]["flags"]["superseded"] is True
    assert by_id[victim.id]["data"]["status"] == "superseded"
    # Shown at its LOGICAL position (+30s), after everything earlier, not promoted.
    times = [_t(e["logical_time"]) for e in events]
    assert times == sorted(times)
    assert _t(f["logical_time"]) == _t(
        next(o for o in events if o["record_id"] == forged.id)["logical_time"]
    )
    assert all(_t(e["logical_time"]) <= _t(f["logical_time"]) for e in events[: events.index(f)])
    node = next(n for n in _graph(client, xid)["nodes"] if n["id"] == forged.id)
    assert node["data"]["provenance_verified"] is False
    # Genuine, on-time observations are not flagged late/untrusted.
    clean = [e for e in events if e["kind"] == "observation" and e["record_id"] != forged.id]
    assert clean and not any(
        e["flags"]["untrusted_timestamp"] or e["flags"]["late_capture"] for e in clean
    )


def test_as_of_seq_excludes_later_evidence_and_shows_earlier_status(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    repo = open_repo(db)
    try:
        obs = repo.list_observations(xid)
        victim = obs[-1]
        boundary = repo.supersede_observation(victim.id)
        tli_seq = repo.list_tool_invocations(xid)[0].ingestion_seq
    finally:
        repo.close()
    full = _events(client, xid)
    status_now = {
        e["record_id"]: e["data"]["status"] for e in full["events"] if e["kind"] == "observation"
    }
    assert status_now[victim.id] == "superseded"

    before = _events(client, xid, as_of_seq=boundary - 1)
    assert before["as_of"] == {
        "seq": boundary - 1,
        "applies_to": ["claim", "tool_invocation", "observation", "verdict"],
        "excluded_kinds": ["finding", "alignment", "manifest"],
        "unfiltered_kinds": [],
    }
    st = {e["record_id"]: e for e in before["events"] if e["kind"] == "observation"}
    assert st[victim.id]["data"]["status"] == "active"
    assert st[victim.id]["flags"]["superseded"] is False
    at = _events(client, xid, as_of_seq=boundary)
    sa = {e["record_id"]: e for e in at["events"] if e["kind"] == "observation"}
    assert sa[victim.id]["flags"]["superseded"] is True

    early = _events(client, xid, as_of_seq=tli_seq)
    assert {e["kind"] for e in early["events"]} == {"tool_invocation"}
    assert all(e["ingestion_seq"] <= tli_seq for e in early["events"])
    assert not any(e["kind"] in ("finding", "alignment", "manifest") for e in before["events"])
    # Historical verdict rows keep is_current from the live selection and current ids.
    live_current = full["current"]
    assert before["current"] == live_current
    for e in before["events"]:
        if e["kind"] == "verdict":
            assert e["is_current"] == (e["record_id"] == live_current["verdict_record_id"])
            assert e["data"]["seq_cutoff"] <= boundary - 1

    g_early = _graph(client, xid, as_of_seq=tli_seq)
    assert g_early["as_of"]["excluded_kinds"] == ["finding", "alignment"]
    assert g_early["as_of"]["unfiltered_kinds"] == ["execution", "manifest", "contract_condition"]
    kinds = {n["kind"] for n in g_early["nodes"]}
    assert kinds == {"execution", "manifest", "contract_condition", "tool_invocation"}
    _assert_graph_invariants(g_early)
    g_mid = _graph(client, xid, as_of_seq=boundary - 1)
    _assert_graph_invariants(g_mid)
    assert not any(n["kind"] in ("finding", "alignment") for n in g_mid["nodes"])
    gn = {n["id"]: n for n in g_mid["nodes"]}
    assert gn[victim.id]["data"]["status"] == "active"
    assert {n["id"] for n in g_mid["nodes"]} < {n["id"] for n in _graph(client, xid)["nodes"]}


@pytest.mark.parametrize("bad", ["-1", "abc", "1.5", ""])
def test_invalid_as_of_seq_is_400(env, bad) -> None:
    client, _ = env
    xid = run(client, "buggy")["execution_id"]
    for path in ("graph", "events"):
        resp = client.get(f"/executions/{xid}/{path}", params={"as_of_seq": bad})
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "validation_error"


def test_older_replay_keeps_current_flags_consistent_with_verdict(env) -> None:
    client, db = env
    xid = run(client, "buggy")["execution_id"]
    repo = open_repo(db)
    try:
        for _ in range(2):  # repeated replays of an OLDER evaluation
            evaluate_and_persist(
                repo, repo._clock, xid, evaluation_time=LOGICAL_START - timedelta(hours=1)
            )
        evaluate_and_persist(
            repo, repo._clock, xid, evaluation_time=LOGICAL_START + timedelta(hours=3)
        )
        evaluate_and_persist(
            repo, repo._clock, xid, evaluation_time=LOGICAL_START - timedelta(hours=2)
        )
    finally:
        repo.close()
    verdict = client.get(f"/executions/{xid}/verdict").json()
    want_v, want_a = verdict["current_verdict"]["id"], verdict["current_alignment"]["id"]
    assert len(verdict["evaluation_history"]) >= 3
    graph, events = _graph(client, xid), _events(client, xid)
    assert (
        graph["current"]
        == events["current"]
        == {
            "verdict_record_id": want_v,
            "alignment_record_id": want_a,
        }
    )
    for rows in (graph["nodes"], events["events"]):
        key = "id" if rows is graph["nodes"] else "record_id"
        cur = [r[key] for r in rows if r["is_current"] is True]
        assert sorted(cur) == sorted([want_v, want_a])
        verdict_rows = [r for r in rows if r["kind"] == "verdict"]
        assert len(verdict_rows) == len(verdict["evaluation_history"])
        assert all(r["is_current"] is (r[key] == want_v) for r in verdict_rows)
        aln_rows = [r for r in rows if r["kind"] == "alignment"]
        assert all(r["is_current"] is (r[key] == want_a) for r in aln_rows)


def test_no_secrets_or_forbidden_values_in_any_body(env) -> None:
    client, db = env
    ids = [
        run(client, "buggy")["execution_id"],
        run(client, "corrected", fault="off")["execution_id"],
    ]
    for xid in ids:
        for path in ("graph", "events"):
            for params in ({}, {"as_of_seq": 3}):
                resp = client.get(f"/executions/{xid}/{path}", params=params)
                body = resp.json()
                assert_no_secrets(body, db)
                for needle in ("provenance_mac", "hmac", "Traceback", "/tmp", "/var/", "sqlite"):
                    assert needle not in resp.text, needle
                assert "payload" not in resp.text
        keys = {
            k
            for k, _ in __import__("tests.api_support", fromlist=["walk"]).walk(
                client.get(f"/executions/{xid}/graph").json()
            )
        }
        assert not (keys & FORBIDDEN_KEYS)


def test_parallel_reads_while_runs_happen_never_error(tmp_path) -> None:
    db = tmp_path / "evidence.sqlite3"
    app = create_app(db_path=db)
    seed_client = TestClient(app)
    xid = run(seed_client, "buggy")["execution_id"]

    def read(i: int) -> tuple[int, int]:
        with TestClient(app) as c:
            return (
                c.get(f"/executions/{xid}/graph").status_code,
                c.get(f"/executions/{xid}/events", params={"as_of_seq": i % 5}).status_code,
            )

    def write(impl: str) -> int:
        with TestClient(app) as c:
            return c.post(SCENARIO_URL, json={"impl": impl}).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        writes = [pool.submit(write, impl) for impl in ("buggy", "corrected", "buggy")]
        reads = [pool.submit(read, i) for i in range(16)]
        assert all(f.result() == 200 for f in writes)
        assert all(f.result() == (200, 200) for f in reads)
