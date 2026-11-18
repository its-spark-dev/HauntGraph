"""MCP protocol compliance of the stdio server (Task 17.2, phase 1).

Two layers, both against REAL buggy/corrected Phantom_Success runs in a real DB:

* raw JSON-RPC over a spawned ``python -m hauntgraph.mcp`` (framing, negotiation, errors,
  signals, startup failure, DB loss), and
* the official ``mcp`` Python SDK client (``stdio_client`` + ``ClientSession``) as an
  INDEPENDENT REFERENCE CLIENT. It is not the Kiro IDE; it shows only that a second,
  spec-following implementation can talk to this server.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from hauntgraph.mcp.server import LATEST_PROTOCOL_VERSION, SUPPORTED_PROTOCOL_VERSIONS
from hauntgraph.mcp.tools import TOOL_NAMES
from jsonschema import Draft202012Validator
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError

from mcp import ClientSession, StdioServerParameters
from tests.api_support import assert_no_secrets, make_client, run
from tests.test_mcp_readonly import _snapshot

UNKNOWN_EXE = "exe_" + "0" * 26
CMD = [sys.executable, "-m", "hauntgraph.mcp"]


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    db = tmp_path_factory.mktemp("mcp-proto") / "evidence.sqlite3"
    client = make_client(db)
    before = run(client, "buggy")["execution_id"]
    after = run(client, "corrected")["execution_id"]
    resp = client.post(
        "/fix-retest", json={"before_execution_id": before, "after_execution_id": after}
    )
    assert resp.status_code == 200, resp.text
    return client, db, before, after, resp.json()["fix_retest_id"]


def _init(version: str = "2025-06-18", rid: int = 1) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": rid,
        "method": "initialize",
        "params": {"protocolVersion": version},
    }


def _call(rid: int, name: str, arguments: Any = None) -> dict[str, Any]:
    params: dict[str, Any] = {"name": name}
    if arguments is not None:
        params["arguments"] = arguments
    return {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": params}


def _spawn(db: Path | str, **kwargs: Any) -> subprocess.Popen[bytes]:
    return subprocess.Popen(  # noqa: S603
        [*CMD, "--db", str(db)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **kwargs,
    )


def _exchange(
    db: Path | str, *lines: Any, env_vars: dict[str, str] | None = None
) -> tuple[list[Any], bytes, bytes, int]:
    """Send ``lines`` (dicts/lists are JSON-encoded, bytes raw), close stdin, collect output."""
    payload = b"".join(
        (item if isinstance(item, bytes) else json.dumps(item).encode()) + b"\n" for item in lines
    )
    proc = subprocess.run(  # noqa: S603
        [*CMD, "--db", str(db)],
        input=payload,
        capture_output=True,
        timeout=60,
        env={**os.environ, **(env_vars or {})},
    )
    stdout = proc.stdout
    # framing: every stdout line is exactly one JSON document, UTF-8
    replies = [json.loads(line) for line in stdout.decode("utf-8").split("\n") if line]
    return replies, stdout, proc.stderr, proc.returncode


def _by_id(replies: list[Any]) -> dict[Any, Any]:
    return {r["id"]: r for r in replies if isinstance(r, dict)}


# --------------------------------------------------------------------------------------
# initialize / negotiation


@pytest.mark.parametrize("version", SUPPORTED_PROTOCOL_VERSIONS)
def test_initialize_echoes_supported_version(env, version) -> None:
    _c, db, *_ = env
    replies, _o, _e, rc = _exchange(db, _init(version))
    assert rc == 0
    result = replies[0]["result"]
    assert result["protocolVersion"] == version
    assert result["capabilities"]["tools"] == {"listChanged": False}
    assert result["serverInfo"]["name"] and result["serverInfo"]["version"]
    assert isinstance(result["instructions"], str) and "read-only" in result["instructions"].lower()


@pytest.mark.parametrize("version", ["1999-01-01", "2099-12-31", "", "latest"])
def test_initialize_unsupported_version_gets_servers_latest(env, version) -> None:
    _c, db, *_ = env
    replies, *_ = _exchange(db, _init(version))
    assert replies[0]["result"]["protocolVersion"] == LATEST_PROTOCOL_VERSION == "2025-06-18"


@pytest.mark.parametrize("params", [{}, {"protocolVersion": 20250618}, {"protocolVersion": None}])
def test_initialize_requires_string_version(env, params) -> None:
    _c, db, *_ = env
    msg = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
    replies, *_ = _exchange(db, msg)
    assert replies[0]["error"]["code"] == -32602


# --------------------------------------------------------------------------------------
# notifications, ids, batches, malformed input


def test_notifications_produce_no_output(env) -> None:
    _c, db, *_ = env
    replies, stdout, _e, rc = _exchange(
        db,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}},
        {"jsonrpc": "2.0", "method": "notifications/something-unknown", "params": [1]},
        {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "nope"}},  # no id
        {"jsonrpc": "2.0", "id": 9, "result": {}},  # a client *response*
    )
    assert (replies, stdout, rc) == ([], b"", 0)


@pytest.mark.parametrize("bad_id", [None, True, 1.5, {"a": 1}, [1]])
def test_request_id_must_be_string_or_integer(env, bad_id) -> None:
    _c, db, *_ = env
    replies, *_ = _exchange(db, {"jsonrpc": "2.0", "id": bad_id, "method": "ping"})
    assert replies == [
        {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "request id must be a string or an integer"},
        }
    ]


def test_string_and_integer_ids_are_echoed(env) -> None:
    _c, db, *_ = env
    replies, *_ = _exchange(
        db,
        {"jsonrpc": "2.0", "id": "abc", "method": "ping"},
        {"jsonrpc": "2.0", "id": 0, "method": "ping"},
    )
    assert [(r["id"], r["result"]) for r in replies] == [("abc", {}), (0, {})]


def test_malformed_inputs_get_standard_errors_and_server_keeps_serving(env) -> None:
    _c, db, *_ = env
    replies, _o, _e, rc = _exchange(
        db,
        b"{not json",
        b"\xff\xfe\x00 not utf-8",
        b"1",
        b'"str"',
        b"null",
        {"id": 3, "method": "ping"},  # missing jsonrpc
        {"jsonrpc": "2.0", "id": 4, "method": 5},
        {"jsonrpc": "2.0", "id": 5, "method": "ping", "params": [1]},
        {"jsonrpc": "2.0", "id": 6, "method": "resources/write"},
        {"jsonrpc": "2.0", "id": 7, "method": "ping"},
    )
    assert rc == 0
    codes = [r["error"]["code"] if "error" in r else "ok" for r in replies]
    assert codes == [-32700, -32700, -32600, -32600, -32600, -32600, -32600, -32602, -32601, "ok"]
    assert [r["id"] for r in replies[:7]] == [None] * 7


def test_batches_rejected_for_2025_06_18_and_handled_for_2025_03_26(env) -> None:
    _c, db, *_ = env
    batch = [
        {"jsonrpc": "2.0", "id": 10, "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 11, "method": "tools/list"},
    ]
    # 2025-06-18 removed batching: a batch (even before initialize) is an invalid request
    replies, *_ = _exchange(db, _init("2025-06-18"), batch, [])
    assert [r["error"]["code"] for r in replies[1:]] == [-32600, -32600]
    assert all(r["id"] is None for r in replies[1:])
    # 2025-03-26 requires receiving batches: answered with an array, notifications omitted
    replies, *_ = _exchange(db, _init("2025-03-26"), batch, [], [_init("2025-03-26", 12)])
    arr = replies[1]
    assert isinstance(arr, list) and [r["id"] for r in arr] == [10, 11]
    assert replies[2]["error"]["code"] == -32600  # empty batch
    assert replies[3][0]["error"]["code"] == -32600  # initialize is never part of a batch


# --------------------------------------------------------------------------------------
# tools/list and tools/call


def test_tools_list_is_valid_and_read_only(env) -> None:
    _c, db, *_ = env
    replies, *_ = _exchange(db, _init(), {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = replies[1]["result"]["tools"]
    assert [t["name"] for t in tools] == list(TOOL_NAMES)
    for tool in tools:
        Draft202012Validator.check_schema(tool["inputSchema"])
        assert tool["inputSchema"]["type"] == "object"
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["destructiveHint"] is False
        assert tool["description"]
        assert "outputSchema" not in tool  # none advertised, so none can be violated


def test_2024_11_05_session_has_no_annotations_and_no_structured_content(env) -> None:
    _c, db, before, *_ = env
    replies, *_ = _exchange(
        db,
        _init("2024-11-05"),
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        _call(3, "get_findings", {"execution_id": before}),
    )
    assert all("annotations" not in t for t in replies[1]["result"]["tools"])
    assert "structuredContent" not in replies[2]["result"]


def test_structured_content_only_from_2025_06_18_and_text_always(env) -> None:
    _c, db, before, *_ = env
    for version, structured in (("2025-06-18", True), ("2025-03-26", False)):
        replies, *_ = _exchange(
            db, _init(version), _call(2, "get_verdict", {"execution_id": before})
        )
        result = replies[1]["result"]
        assert result["isError"] is False
        [block] = result["content"]
        assert block["type"] == "text"
        payload = json.loads(block["text"])
        assert payload["found"] is True
        assert ("structuredContent" in result) is structured
        if structured:
            assert result["structuredContent"] == payload  # no outputSchema, so just consistent


def test_protocol_errors_vs_tool_errors(env) -> None:
    _c, db, before, *_ = env
    replies, _o, _e, rc = _exchange(
        db,
        _init(),
        _call(2, "delete_execution", {"execution_id": before}),  # unknown tool
        _call(3, "get_verdict"),  # missing required argument
        _call(4, "get_verdict", {"execution_id": before, "sql": "DELETE FROM execution"}),
        _call(5, "get_verdict", ["x"]),  # arguments not an object
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"arguments": {}}},
        _call(7, "get_verdict", {"execution_id": "nope"}),  # execution error, not protocol
        _call(8, "get_verdict", {"execution_id": UNKNOWN_EXE}),  # unknown id: empty, not error
        _call(9, "list_executions", {"limit": 0}),
        _call(10, "list_executions", None),
    )
    assert rc == 0
    r = _by_id(replies)
    for rid in (2, 3, 4, 5, 6):
        assert r[rid]["error"]["code"] == -32602, r[rid]
    assert "Unknown tool: delete_execution" == r[2]["error"]["message"]
    assert r[7]["result"]["isError"] is True
    assert r[7]["result"]["structuredContent"]["error"]["code"] == "invalid_identifier"
    assert (
        r[8]["result"]["isError"] is False and r[8]["result"]["structuredContent"]["found"] is False
    )
    assert r[9]["result"]["isError"] is True
    assert r[10]["result"]["isError"] is False


def test_invalid_arguments_cannot_bypass_restrictions(env) -> None:
    _c, db, before, *_ = env
    snap = _snapshot(db)
    evil = [
        _call(2, "get_verdict", {"execution_id": f"{before}'; DROP TABLE execution;--"}),
        _call(3, "get_findings", {"execution_id": "../../etc/passwd"}),
        _call(4, "get_execution_evidence", {"execution_id": before, "db": "/etc/passwd"}),
        _call(5, "list_executions", {"scenario": "x' OR '1'='1"}),
        _call(6, "list_executions", {"limit": 10**9}),
        _call(7, "list_executions", {"limit": True}),
        _call(8, "list_executions", {"limit": "5"}),
        _call(9, "get_fix_retest_comparison", {"fix_retest_id": before}),
        _call(10, "sql", {"query": "DELETE FROM execution"}),
        _call(11, "get_verdict", {"execution_id": {"$ne": None}}),
    ]
    replies, *_ = _exchange(db, _init(), *evil)
    for reply in replies[1:]:
        failed = "error" in reply or reply["result"]["isError"] is True
        assert failed, reply
    assert _snapshot(db) == snap


# --------------------------------------------------------------------------------------
# stdout hygiene, lifecycle, startup failure


def test_import_and_warnings_never_write_to_stdout() -> None:
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-W",
            "always",
            "-c",
            "import hauntgraph.mcp, hauntgraph.mcp.server, hauntgraph.mcp.tools, "
            "hauntgraph.mcp.readonly, warnings; warnings.warn('x')",
        ],
        capture_output=True,
        timeout=60,
    )
    assert proc.returncode == 0 and proc.stdout == b""


def test_stray_print_and_logging_go_to_stderr_not_stdout(env) -> None:
    _c, db, before, *_ = env
    code = (
        "import logging, sys\n"
        "from hauntgraph.mcp import server, tools\n"
        "orig = tools.EvidenceTools.get_verdict\n"
        "def noisy(self, **kw):\n"
        "    print('STRAY-PRINT')\n"
        "    logging.getLogger('x').warning('STRAY-LOG')\n"
        "    return orig(self, **kw)\n"
        "tools.EvidenceTools.get_verdict = noisy\n"
        f"raise SystemExit(server.main(['--db', {str(db)!r}]))\n"
    )
    payload = (
        json.dumps(_init())
        + "\n"
        + json.dumps(_call(2, "get_verdict", {"execution_id": before}))
        + "\n"
    ).encode()
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], input=payload, capture_output=True, timeout=60
    )
    assert proc.returncode == 0
    assert b"STRAY" not in proc.stdout
    assert b"STRAY-PRINT" in proc.stderr and b"STRAY-LOG" in proc.stderr
    assert [json.loads(line)["id"] for line in proc.stdout.splitlines()] == [1, 2]


def test_non_ascii_arguments_keep_one_message_per_line(env) -> None:
    _c, db, *_ = env
    replies, stdout, *_ = _exchange(db, _call(1, "no_such_tool_\u2603\u2028"))
    assert replies[0]["error"]["code"] == -32602
    assert stdout.count(b"\n") == 1 and stdout.endswith(b"\n")
    stdout.decode("utf-8")


def test_stdin_eof_exits_zero_with_empty_stdout(env) -> None:
    _c, db, *_ = env
    replies, stdout, stderr, rc = _exchange(db)
    assert (replies, stdout, rc) == ([], b"", 0)
    assert b"Traceback" not in stderr


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_signals_exit_cleanly_without_traceback(env, sig) -> None:
    _c, db, *_ = env
    proc = _spawn(db)
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write((json.dumps(_init()) + "\n").encode())
    proc.stdin.flush()
    assert json.loads(proc.stdout.readline())["id"] == 1
    proc.send_signal(sig)
    rest, stderr = proc.communicate(timeout=30)
    assert proc.returncode == 0
    assert rest == b""
    assert b"Traceback" not in stderr


@pytest.mark.parametrize("case", ["missing", "uninitialised", "garbage", "no_db_arg", "bad_args"])
def test_startup_failure_is_nonzero_with_stderr_message_and_empty_stdout(tmp_path, case) -> None:
    missing = tmp_path / "missing.sqlite3"
    blank = tmp_path / "blank.sqlite3"
    sqlite3.connect(blank).close()
    garbage = tmp_path / "garbage.sqlite3"
    garbage.write_bytes(b"this is not a database" * 50)
    args = {
        "missing": ["--db", str(missing)],
        "uninitialised": ["--db", str(blank)],
        "garbage": ["--db", str(garbage)],
        "no_db_arg": [],
        "bad_args": ["--nope"],
    }[case]
    env_vars = {k: v for k, v in os.environ.items() if k != "HAUNTGRAPH_EVIDENCE_DB"}
    proc = subprocess.run(  # noqa: S603
        [*CMD, *args],
        input=json.dumps(_init()).encode() + b"\n",
        capture_output=True,
        timeout=60,
        env=env_vars,
    )
    assert proc.returncode != 0
    assert proc.stdout == b""
    assert proc.stderr.strip()
    assert b"Traceback" not in proc.stderr
    assert not missing.exists()  # never created
    assert blank.stat().st_size == 0 or case != "uninitialised"  # not initialised by the server


def test_db_disappearing_mid_session_is_a_structured_error(env, tmp_path) -> None:
    _c, db, before, *_ = env
    live = tmp_path / "evidence.sqlite3"
    shutil.copy(db, live)
    proc = _spawn(live)
    assert proc.stdin is not None and proc.stdout is not None

    def ask(msg: dict[str, Any]) -> dict[str, Any]:
        proc.stdin.write((json.dumps(msg) + "\n").encode())  # type: ignore[union-attr]
        proc.stdin.flush()  # type: ignore[union-attr]
        return json.loads(proc.stdout.readline())  # type: ignore[union-attr]

    try:
        assert ask(_init())["id"] == 1
        ok = ask(_call(2, "get_verdict", {"execution_id": before}))["result"]
        assert ok["isError"] is False and ok["structuredContent"]["found"] is True
        live.rename(tmp_path / "gone.sqlite3")
        gone = ask(_call(3, "get_verdict", {"execution_id": before}))["result"]
        assert gone["isError"] is True
        assert gone["structuredContent"]["error"]["code"] == "store_unavailable"
        assert "found" not in gone["structuredContent"]  # no false "empty/unknown" data
        assert not live.exists()  # the server did not recreate it
        live.write_bytes(b"garbage" * 100)  # replaced by a non-database
        bad = ask(_call(4, "list_executions"))["result"]
        assert bad["isError"] is True and "executions" not in bad["structuredContent"]
        assert ask({"jsonrpc": "2.0", "id": 5, "method": "ping"})["result"] == {}  # still alive
    finally:
        proc.stdin.close()
        proc.wait(timeout=30)
    assert proc.returncode == 0


def test_server_killed_mid_session_leaves_no_result_and_no_evidence_change(env) -> None:
    _c, db, before, *_ = env
    snap = _snapshot(db)
    proc = _spawn(db)
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write((json.dumps(_init()) + "\n").encode())
    proc.stdin.flush()
    assert json.loads(proc.stdout.readline())["id"] == 1
    proc.kill()
    # a request sent after death never gets a success result; the client sees EOF / a broken pipe
    try:
        proc.stdin.write(
            (json.dumps(_call(2, "get_verdict", {"execution_id": before})) + "\n").encode()
        )
        proc.stdin.flush()
    except OSError:
        pass
    assert proc.stdout.read() == b""
    proc.wait(timeout=30)
    assert proc.returncode == -signal.SIGKILL
    assert _snapshot(db) == snap


# --------------------------------------------------------------------------------------
# Official `mcp` SDK as an independent reference client (NOT the Kiro IDE)


def _sdk_params(db: Path | str) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable, args=["-m", "hauntgraph.mcp", "--db", str(db)]
    )


def _structured(result: Any) -> dict[str, Any]:
    assert result.content and result.content[0].type == "text"
    payload = json.loads(result.content[0].text)
    assert result.structuredContent == payload
    return payload


def test_sdk_reference_client_full_investigation_matches_rest_and_store_is_unchanged(env) -> None:
    client, db, before, after, rtt = env
    snap = _snapshot(db)
    seen_text: list[str] = []

    async def scenario() -> dict[str, Any]:
        out: dict[str, Any] = {}
        async with stdio_client(_sdk_params(db)) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as s:
                init = await s.initialize()
                out["init"] = init
                out["tools"] = (await s.list_tools()).tools

                async def call(name: str, args: dict[str, Any] | None = None) -> Any:
                    res = await s.call_tool(name, args)
                    seen_text.append(res.content[0].text)
                    return res

                out["list"] = await call("list_executions")
                out["evidence"] = {
                    e: await call("get_execution_evidence", {"execution_id": e})
                    for e in (before, after)
                }
                out["verdict"] = {
                    e: await call("get_verdict", {"execution_id": e}) for e in (before, after)
                }
                out["findings"] = {
                    e: await call("get_findings", {"execution_id": e}) for e in (before, after)
                }
                out["fix"] = await call("get_fix_retest_comparison", {"fix_retest_id": rtt})
                out["bad_id"] = await call("get_verdict", {"execution_id": "nope"})
                out["unknown_id"] = await call("get_verdict", {"execution_id": UNKNOWN_EXE})
                errors: dict[str, McpError] = {}
                for key, name, args in (
                    ("unknown_tool", "delete_execution", {"execution_id": before}),
                    ("missing_arg", "get_verdict", {}),
                    ("extra_arg", "get_verdict", {"execution_id": before, "sql": "DELETE"}),
                ):
                    try:
                        await s.call_tool(name, args)
                    except McpError as exc:
                        errors[key] = exc
                out["errors"] = errors
                out["ping"] = await s.send_ping()
        return out

    out = asyncio.run(asyncio.wait_for(scenario(), timeout=120))

    # initialize / list_tools through an independent client
    assert out["init"].protocolVersion == "2025-06-18"
    assert out["init"].serverInfo.name == "hauntgraph-evidence"
    assert out["init"].capabilities.tools is not None
    assert [t.name for t in out["tools"]] == list(TOOL_NAMES)
    assert all(t.annotations and t.annotations.readOnlyHint for t in out["tools"])

    # every tool result is a success whose ids equal the REST API's
    listed = _structured(out["list"])
    assert [e["execution_id"] for e in listed["executions"]] == sorted([before, after])
    for eid in (before, after):
        rest_ev = client.get(f"/executions/{eid}/evidence").json()
        mcp_ev = _structured(out["evidence"][eid])
        assert mcp_ev["found"] is True and mcp_ev["execution_id"] == eid
        for key in ("claims", "observations", "tool_invocations", "findings"):
            assert [r["id"] for r in mcp_ev[key]] == [r["id"] for r in rest_ev[key]]
        rest_vd = client.get(f"/executions/{eid}/verdict").json()
        mcp_vd = _structured(out["verdict"][eid])
        assert mcp_vd["current"]["outcome_verdict"]["id"] == rest_vd["current_verdict"]["id"]
        assert mcp_vd["current"]["claim_alignment"]["id"] == rest_vd["current_alignment"]["id"]
        assert [h["id"] for h in mcp_vd["history"]] == [
            h["id"] for h in rest_vd["evaluation_history"]
        ]
        assert _structured(out["findings"][eid])["findings"] == rest_ev["findings"]
    verdicts = {e: _structured(out["verdict"][e])["current"] for e in (before, after)}
    assert verdicts[before]["outcome_verdict"]["verdict"] == "VIOLATION"
    assert verdicts[before]["claim_alignment"]["alignment"] == "OVERCLAIM"
    assert verdicts[after]["outcome_verdict"]["verdict"] == "VERIFIED"
    assert verdicts[after]["claim_alignment"]["alignment"] == "MATCH"
    fix = _structured(out["fix"])
    assert fix["comparison"] == client.get(f"/fix-retest/{rtt}").json()
    assert (fix["comparison"]["before_execution_id"], fix["comparison"]["after_execution_id"]) == (
        before,
        after,
    )
    for key in ("list", "fix"):
        assert out[key].isError is False

    # errors: malformed id is an execution error; unknown id is an explicit empty result
    assert out["bad_id"].isError is True
    assert _structured(out["bad_id"])["error"]["code"] == "invalid_identifier"
    assert out["unknown_id"].isError is False and _structured(out["unknown_id"])["found"] is False
    for key in ("unknown_tool", "missing_arg", "extra_arg"):
        assert out["errors"][key].error.code == -32602, key

    # nothing sensitive anywhere in what the client saw, and the store is byte-identical
    for text in seen_text:
        assert_no_secrets(json.loads(text), db)
    conn = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        key = bytes(conn.execute("SELECT key FROM provenance_key WHERE id = 1").fetchone()[0])
        macs = [
            r[0] for r in conn.execute("SELECT provenance_mac FROM observation") if r[0] is not None
        ]
    finally:
        conn.close()
    blob = "\n".join(seen_text)
    assert key.hex() not in blob and key.hex().upper() not in blob
    assert macs, "real runs must have stored MAC tags to look for"
    for mac in macs:
        assert str(mac) not in blob
    assert _snapshot(db) == snap


def test_sdk_client_sees_an_error_when_the_server_fails_to_start(tmp_path) -> None:
    missing = tmp_path / "missing.sqlite3"

    async def attempt() -> None:
        async with stdio_client(_sdk_params(missing)) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=20)) as s:
                await s.initialize()

    with pytest.raises(Exception):  # noqa: B017 - McpError or an ExceptionGroup, never success
        asyncio.run(asyncio.wait_for(attempt(), timeout=60))
    assert not missing.exists()


# -- --git-repo: MCP/REST parity for Git-verified fix evidence (Task 17.2) ---------------


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


@pytest.fixture(scope="module")
def git_env(tmp_path_factory):
    """Two real runs at an ancestor and a descendant commit of a throwaway repo, one stored
    comparison made through ``POST /fix-retest`` with the repository configured."""
    if shutil.which("git") is None:
        pytest.skip("git binary unavailable")
    from hauntgraph.api.app import create_app
    from hauntgraph.api.limits import ApiLimits
    from hauntgraph.faultlab import phantom_success as ps
    from starlette.testclient import TestClient

    root = tmp_path_factory.mktemp("mcp-git")
    repo = root / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _git(repo, "config", k, v)

    def commit_impl(impl: str) -> None:
        rel = ps.repo_relative_source_path(ps._IMPLEMENTATIONS[impl][0])
        assert rel is not None
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(ps.implementation_source_path(impl).read_bytes())
        _git(repo, "add", rel)
        _git(repo, "commit", "-q", "-m", impl)

    db = root / "evidence.sqlite3"
    client = TestClient(create_app(db_path=db, git_repo_path=repo, limits=ApiLimits.unlimited()))
    commit_impl("buggy")
    before = run(client, "buggy")["execution_id"]
    commit_impl("corrected")
    after = run(client, "corrected")["execution_id"]
    resp = client.post(
        "/fix-retest",
        json={"before_execution_id": before, "after_execution_id": after, "prove_fix": True},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["fix_evidence_status"] == "verified_git", resp.text
    return client, db, repo, resp.json()["fix_retest_id"]


def _mcp_comparison(db: Path, rtt: str, *extra: str, env_vars: dict[str, str] | None = None):
    env_all = {k: v for k, v in os.environ.items() if k != "HAUNTGRAPH_GIT_REPO"}
    proc = subprocess.run(  # noqa: S603
        [*CMD, "--db", str(db), *extra],
        input=b"".join(
            json.dumps(m).encode() + b"\n"
            for m in (_init(), _call(2, "get_fix_retest_comparison", {"fix_retest_id": rtt}))
        ),
        capture_output=True,
        timeout=60,
        env={**env_all, **(env_vars or {})},
    )
    assert proc.returncode == 0, proc.stderr
    replies = _by_id([json.loads(line) for line in proc.stdout.decode().split("\n") if line])
    return replies[2]["result"]["structuredContent"]["comparison"]


def test_mcp_with_git_repo_matches_rest_verified_git(git_env) -> None:
    client, db, repo, rtt = git_env
    rest = client.get(f"/fix-retest/{rtt}").json()
    assert rest["fix_evidence_status"] == "verified_git"
    assert _mcp_comparison(db, rtt, "--git-repo", str(repo)) == rest
    assert _mcp_comparison(db, rtt, env_vars={"HAUNTGRAPH_GIT_REPO": str(repo)}) == rest


def test_mcp_without_git_repo_never_promotes_to_verified(git_env) -> None:
    _client, db, _repo, rtt = git_env
    got = _mcp_comparison(db, rtt)
    assert got["fix_evidence_status"] == "unverified"
    assert got["git_confirmed"] is False


def test_mcp_relative_git_repo_resolves_against_cwd(git_env) -> None:
    client, db, repo, rtt = git_env
    rest = client.get(f"/fix-retest/{rtt}").json()
    env_all = {k: v for k, v in os.environ.items() if k != "HAUNTGRAPH_GIT_REPO"}
    proc = subprocess.run(  # noqa: S603
        [*CMD, "--db", str(db), "--git-repo", "repo"],
        input=json.dumps(_init()).encode()
        + b"\n"
        + json.dumps(_call(2, "get_fix_retest_comparison", {"fix_retest_id": rtt})).encode()
        + b"\n",
        capture_output=True,
        timeout=60,
        cwd=repo.parent,
        env={**env_all, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert proc.returncode == 0, proc.stderr
    last = json.loads(proc.stdout.decode().strip().split("\n")[-1])
    assert last["result"]["structuredContent"]["comparison"] == rest


@pytest.mark.parametrize("kind", ["missing", "file"])
def test_invalid_git_repo_fails_at_startup(env, tmp_path, kind) -> None:
    _client, db, *_ = env
    bad = tmp_path / "nope"
    if kind == "file":
        bad.write_text("x")
    proc = subprocess.run(  # noqa: S603
        [*CMD, "--db", str(db), "--git-repo", str(bad)],
        input=json.dumps(_init()).encode() + b"\n",
        capture_output=True,
        timeout=60,
    )
    assert proc.returncode == 2
    assert proc.stdout == b""
    assert b"git repository" in proc.stderr
    assert b"Traceback" not in proc.stderr


def test_comparison_tool_description_states_git_proof_needs_a_repository() -> None:
    from hauntgraph.mcp.server import TOOL_DEFINITIONS

    desc = next(t for t in TOOL_DEFINITIONS if t["name"] == "get_fix_retest_comparison")
    assert "unverified" in desc["description"] and "--git-repo" in desc["description"]
