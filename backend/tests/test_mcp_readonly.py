"""Read-only MCP tools over the Evidence_Store (Task 17.1, R10). Real runs, real DB."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from hauntgraph.mcp.readonly import ReadOnlyRepository, StoreUnavailableError
from hauntgraph.mcp.server import TOOL_DEFINITIONS, handle_message
from hauntgraph.mcp.tools import TOOL_NAMES, EvidenceTools

from tests.api_support import assert_no_secrets, make_client, run

UNKNOWN_EXE = "exe_" + "0" * 26
UNKNOWN_RTT = "rtt_" + "0" * 26


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    db = tmp_path_factory.mktemp("mcp") / "evidence.sqlite3"
    client = make_client(db)
    before = run(client, "buggy")["execution_id"]
    after = run(client, "corrected")["execution_id"]
    resp = client.post(
        "/fix-retest", json={"before_execution_id": before, "after_execution_id": after}
    )
    assert resp.status_code == 200, resp.text
    return client, db, before, after, resp.json()["fix_retest_id"]


def _snapshot(db: Path) -> tuple[str, dict[str, int]]:
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    conn = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        counts = {
            t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]  # noqa: S608
            for t in tables
        }
    finally:
        conn.close()
    return digest, counts


def test_mcp_readonly_no_mutation(env) -> None:
    _client, db, before, _after, rtt = env
    observer = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    version0 = observer.execute("PRAGMA data_version").fetchone()[0]
    snap0 = _snapshot(db)

    # the connection itself rejects every kind of write, even after query_only is switched off
    repo = ReadOnlyRepository.open_readonly(db)
    try:
        for sql in (
            f"DELETE FROM execution WHERE id = '{before}'",
            f"UPDATE execution SET scenario = 'x' WHERE id = '{before}'",
            "INSERT INTO ingestion_counter (id, seq) VALUES (99, 1)",
            "DROP TABLE execution",
            "CREATE TABLE evil (x)",
        ):
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                repo.connection.execute(sql)
        repo.connection.execute("PRAGMA query_only = OFF")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            repo.connection.execute(f"DELETE FROM execution WHERE id = '{before}'")
    finally:
        repo.close()

    # the tool surface has no write tool and refuses any other name without running it
    tools = EvidenceTools(db)
    assert set(TOOL_NAMES) == {t["name"] for t in TOOL_DEFINITIONS}
    assert all(t["annotations"]["readOnlyHint"] for t in TOOL_DEFINITIONS)
    for name in ("insert_observation", "delete_execution", "update_verdict", "run_scenario", "sql"):
        out = tools.call_tool(name, {"execution_id": before, "sql": "DELETE FROM execution"})
        assert out["error"]["code"] == "read_only"
    # SQL smuggled through an identifier is rejected as malformed, never executed
    for name in ("get_verdict", "get_findings", "get_execution_evidence"):
        out = tools.call_tool(name, {"execution_id": f"{before}'; DROP TABLE execution;--"})
        assert out["error"]["code"] == "invalid_identifier"
    assert tools.call_tool("get_verdict", {"execution_id": before, "extra": 1})["error"][
        "code"
    ] == ("invalid_arguments")
    # real reads, including every tool, leave the store untouched
    tools.call_tool("list_executions")
    tools.call_tool("get_execution_evidence", {"execution_id": before})
    tools.call_tool("get_verdict", {"execution_id": before})
    tools.call_tool("get_findings", {"execution_id": before})
    tools.call_tool("get_fix_retest_comparison", {"fix_retest_id": rtt})

    assert _snapshot(db) == snap0
    assert observer.execute("PRAGMA data_version").fetchone()[0] == version0
    observer.close()


def test_mcp_never_creates_or_initialises_a_store(tmp_path) -> None:
    missing = tmp_path / "nope.sqlite3"
    out = EvidenceTools(missing).call_tool("list_executions")
    assert out["error"]["code"] == "store_unavailable"
    assert not missing.exists()
    blank = tmp_path / "blank.sqlite3"
    sqlite3.connect(blank).close()
    before = blank.read_bytes()
    assert EvidenceTools(blank).call_tool("list_executions")["error"]["code"] == "store_unavailable"
    assert blank.read_bytes() == before
    with pytest.raises(StoreUnavailableError):
        EvidenceTools("")


def test_mcp_unknown_id_empty(env) -> None:
    _client, db, *_ = env
    tools = EvidenceTools(db)
    ev = tools.call_tool("get_execution_evidence", {"execution_id": UNKNOWN_EXE})
    assert ev["found"] is False and ev["execution_id"] == UNKNOWN_EXE
    assert (ev["claims"], ev["observations"], ev["tool_invocations"], ev["findings"]) == (
        [],
        [],
        [],
        [],
    )
    vd = tools.call_tool("get_verdict", {"execution_id": UNKNOWN_EXE})
    assert vd["found"] is False and vd["history"] == []
    assert vd["current"] == {"outcome_verdict": None, "claim_alignment": None}
    fd = tools.call_tool("get_findings", {"execution_id": UNKNOWN_EXE})
    assert fd == {"found": False, "execution_id": UNKNOWN_EXE, "findings": []}
    fx = tools.call_tool("get_fix_retest_comparison", {"fix_retest_id": UNKNOWN_RTT})
    assert fx == {"found": False, "fix_retest_id": UNKNOWN_RTT, "comparison": None}
    empty = tools.call_tool("list_executions", {"scenario": "no_such_scenario"})
    assert empty == {"executions": [], "count": 0}
    # malformed ids are a structured error, distinct from "not found"
    for name, args in (
        ("get_verdict", {"execution_id": "nope"}),
        ("get_findings", {"execution_id": 5}),
        ("get_fix_retest_comparison", {"fix_retest_id": "exe_" + "0" * 26}),
        ("list_executions", {"limit": 0}),
        ("list_executions", {"scenario": "a b; drop"}),
    ):
        assert tools.call_tool(name, args)["error"]["code"] in {
            "invalid_identifier",
            "invalid_arguments",
        }


def test_mcp_identifier_match(env) -> None:
    client, db, before, after, rtt = env
    tools = EvidenceTools(db)

    listed = tools.call_tool("list_executions")
    assert [e["execution_id"] for e in listed["executions"]] == sorted([before, after])
    by_id = {e["execution_id"]: e for e in listed["executions"]}

    for eid, label, verdict, alignment in (
        (before, "buggy-v1", "VIOLATION", "OVERCLAIM"),
        (after, "corrected-v1", "VERIFIED", "MATCH"),
    ):
        rest_ev = client.get(f"/executions/{eid}/evidence").json()
        mcp_ev = tools.call_tool("get_execution_evidence", {"execution_id": eid})
        assert mcp_ev["found"] is True and mcp_ev["execution_id"] == eid
        for key in ("claims", "observations", "tool_invocations", "findings"):
            assert [r["id"] for r in mcp_ev[key]] == [r["id"] for r in rest_ev[key]]
            assert mcp_ev[key] == rest_ev[key]
        assert mcp_ev["observations"], "real run must have observations"
        for obs in mcp_ev["observations"]:
            assert set(obs["provenance"]) == {
                "producer_id",
                "source_of_truth_id",
                "snapshot_id",
                "condition_binding",
                "verified",
            }
        assert any(o["provenance"]["verified"] for o in mcp_ev["observations"])

        rest_vd = client.get(f"/executions/{eid}/verdict").json()
        mcp_vd = tools.call_tool("get_verdict", {"execution_id": eid})
        assert mcp_vd["current"]["outcome_verdict"] == rest_vd["current_verdict"]
        assert mcp_vd["current"]["claim_alignment"] == rest_vd["current_alignment"]
        assert mcp_vd["history"] == rest_vd["evaluation_history"]
        assert mcp_vd["alignment_history"] == rest_vd["alignment_history"]
        assert mcp_vd["current"]["outcome_verdict"]["verdict"] == verdict
        assert mcp_vd["current"]["claim_alignment"]["alignment"] == alignment
        current_ids = [h["id"] for h in mcp_vd["history"] if h["is_current"]]
        assert current_ids == [mcp_vd["current"]["outcome_verdict"]["id"]]

        rest_fd = rest_ev["findings"]
        mcp_fd = tools.call_tool("get_findings", {"execution_id": eid})
        assert mcp_fd["findings"] == rest_fd

        summary = by_id[eid]
        assert summary["implementation_version_label"] == label
        assert summary["current_verdict"] == rest_vd["current_verdict"]
        assert summary["current_alignment"] == rest_vd["current_alignment"]

    rest_cmp = client.get(f"/fix-retest/{rtt}").json()
    mcp_cmp = tools.call_tool("get_fix_retest_comparison", {"fix_retest_id": rtt})
    assert mcp_cmp["found"] is True and mcp_cmp["fix_retest_id"] == rtt
    assert mcp_cmp["comparison"] == rest_cmp
    assert (
        mcp_cmp["comparison"]["before_execution_id"],
        mcp_cmp["comparison"]["after_execution_id"],
    ) == (
        before,
        after,
    )

    # nothing sensitive in any response
    for payload in (
        listed,
        mcp_cmp,
        tools.call_tool("get_execution_evidence", {"execution_id": before}),
    ):
        assert_no_secrets(payload, db)


def test_mcp_stdio_server_roundtrip(env) -> None:
    _client, db, before, *_ = env
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_verdict", "arguments": {"execution_id": before}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "delete_execution", "arguments": {"execution_id": before}},
        },
    ]
    snap = _snapshot(db)
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "hauntgraph.mcp", "--db", str(db)],
        input="\n".join(json.dumps(r) for r in requests) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    replies = {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}
    assert set(replies) == {1, 2, 3, 4}  # the notification got no reply
    assert replies[1]["result"]["protocolVersion"] == "2025-03-26"
    assert [t["name"] for t in replies[2]["result"]["tools"]] == list(TOOL_NAMES)
    assert replies[3]["result"]["isError"] is False
    assert replies[3]["result"]["structuredContent"]["current"]["outcome_verdict"]["verdict"] == (
        "VIOLATION"
    )
    assert replies[4]["result"]["isError"] is True
    assert replies[4]["result"]["structuredContent"]["error"]["code"] == "read_only"
    assert _snapshot(db) == snap


def test_handle_message_rejects_garbage(env) -> None:
    _client, db, *_ = env
    tools = EvidenceTools(db)
    assert handle_message(tools, ["x"])["error"]["code"] == -32600
    assert (
        handle_message(tools, {"jsonrpc": "2.0", "id": 1, "method": "resources/write"})["error"][
            "code"
        ]
        == -32601
    )
