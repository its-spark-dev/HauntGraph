"""Minimal stdio MCP server (newline-delimited JSON-RPC 2.0) for the read-only tools.

No third-party MCP SDK is required at runtime (the official SDK changed its server API
between 1.x and 2.x; this server needs only ``initialize``, ``tools/list``,
``tools/call`` and ``ping``). Run with ``python -m hauntgraph.mcp`` or the
``hauntgraph-mcp`` script. The evidence DB comes from ``HAUNTGRAPH_EVIDENCE_DB`` or
``--db``; a missing or uninitialised DB is a startup failure (exit 2, message on stderr,
nothing on stdout). An optional ``--git-repo`` (or ``HAUNTGRAPH_GIT_REPO``) must be an
existing directory; it is only read, to confirm fix evidence.

Protocol (MCP 2025-06-18, with 2025-03-26 and 2024-11-05 accepted): the client's
``protocolVersion`` is echoed only when supported, otherwise the server's latest is
returned. An unknown tool name or structurally invalid arguments is a JSON-RPC
``-32602`` protocol error; failures while running a tool (malformed id, store
unavailable) are ``isError`` results. Only the five tools in
:data:`hauntgraph.mcp.tools.TOOL_NAMES` are advertised and every one carries
``readOnlyHint``. stdout carries protocol messages only; diagnostics go to stderr.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import signal
import sys
from dataclasses import dataclass
from typing import IO, Any

from hauntgraph.api.config import ENV_GIT_REPO
from hauntgraph.mcp.readonly import StoreUnavailableError
from hauntgraph.mcp.tools import MAX_LIST_LIMIT, TOOL_NAMES, EvidenceTools

SERVER_NAME = "hauntgraph-evidence"
SERVER_VERSION = "0.1.0"
#: Newest first. The first entry is the version offered when the client's is unsupported.
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL_VERSION = SUPPORTED_PROTOCOL_VERSIONS[0]
INSTRUCTIONS = (
    "Read-only access to the HauntGraph evidence store. Tools return stored executions, "
    "evidence, verdicts, findings and fix/retest comparisons; nothing can be written."
)
_log = logging.getLogger("hauntgraph.mcp")

_EXEC_ID = {
    "type": "string",
    "pattern": r"^exe_[0-9A-Za-z]{26}$",
    "description": "Stable execution id (exe_<ULID>).",
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_executions",
        "description": "List stored executions with their current verdict and claim alignment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "string"},
                "implementation_version_label": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST_LIMIT},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_execution_evidence",
        "description": "Claims, observations (with provenance), tool invocations and findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"execution_id": _EXEC_ID},
            "required": ["execution_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_verdict",
        "description": "Stored current verdict and claim alignment plus the full history.",
        "inputSchema": {
            "type": "object",
            "properties": {"execution_id": _EXEC_ID},
            "required": ["execution_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_findings",
        "description": "Stored verification findings of an execution.",
        "inputSchema": {
            "type": "object",
            "properties": {"execution_id": _EXEC_ID},
            "required": ["execution_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_fix_retest_comparison",
        "description": (
            "Stored before/after fix-retest comparison. Git proof (verified_git) needs a "
            "repository configured for this server (--git-repo or HAUNTGRAPH_GIT_REPO); "
            "without one the fix evidence is reported unverified."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fix_retest_id": {"type": "string", "pattern": r"^rtt_[0-9A-Za-z]{26}$"}
            },
            "required": ["fix_retest_id"],
            "additionalProperties": False,
        },
    },
]
for _tool in TOOL_DEFINITIONS:
    _tool["annotations"] = {"readOnlyHint": True, "destructiveHint": False}
assert tuple(t["name"] for t in TOOL_DEFINITIONS) == TOOL_NAMES


@dataclass
class Session:
    """Per-connection state: the protocol version agreed by ``initialize``."""

    protocol_version: str = LATEST_PROTOCOL_VERSION


class _Shutdown(BaseException):
    """Raised from the SIGTERM/SIGINT handler to leave the read loop cleanly."""


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _tool_list(version: str) -> list[dict[str, Any]]:
    tools = [dict(t) for t in TOOL_DEFINITIONS]
    if version == "2024-11-05":  # tool annotations were introduced in 2025-03-26
        for tool in tools:
            tool.pop("annotations", None)
    return tools


def _arguments_problem(name: str, arguments: dict[str, Any]) -> str | None:
    """Structural check against the advertised inputSchema (unknown/missing properties)."""
    schema = next(t for t in TOOL_DEFINITIONS if t["name"] == name)["inputSchema"]
    unknown = sorted(set(arguments) - set(schema["properties"]))
    if unknown:
        return f"unexpected argument(s): {', '.join(unknown)}"
    missing = [k for k in schema.get("required", []) if k not in arguments]
    return f"missing required argument(s): {', '.join(missing)}" if missing else None


def _call_tool(
    tools: EvidenceTools, request_id: Any, params: dict[str, Any], session: Session
) -> dict[str, Any]:
    name = params.get("name")
    if not isinstance(name, str):
        return _error(request_id, -32602, "tool name is required")
    if name not in TOOL_NAMES:
        return _error(request_id, -32602, f"Unknown tool: {name}")
    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return _error(request_id, -32602, "arguments must be an object")
    problem = _arguments_problem(name, arguments)
    if problem is not None:
        return _error(request_id, -32602, f"Invalid arguments for {name}: {problem}")
    payload = tools.call_tool(name, arguments)
    result: dict[str, Any] = {
        "content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
        "isError": "error" in payload,
    }
    if session.protocol_version >= "2025-06-18":  # structuredContent exists from 2025-06-18
        result["structuredContent"] = payload
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _handle_request(
    tools: EvidenceTools, request_id: Any, method: str, params: dict[str, Any], session: Session
) -> dict[str, Any]:
    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            return _error(request_id, -32602, "protocolVersion is required")
        session.protocol_version = (
            version if version in SUPPORTED_PROTOCOL_VERSIONS else LATEST_PROTOCOL_VERSION
        )
        result: dict[str, Any] = {
            "protocolVersion": session.protocol_version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": _tool_list(session.protocol_version)}
    elif method == "tools/call":
        return _call_tool(tools, request_id, params, session)
    else:
        return _error(request_id, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _handle_one(tools: EvidenceTools, message: Any, session: Session) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "invalid request")
    method = message.get("method")
    if not isinstance(method, str):
        if "id" in message and ("result" in message or "error" in message):
            return None  # a client response; this server sends no requests
        return _error(None, -32600, "invalid request")
    if "id" not in message:  # notification (initialized, cancelled, ...): never answered
        return None
    request_id = message["id"]
    if isinstance(request_id, bool) or not isinstance(request_id, (int, str)):
        return _error(None, -32600, "request id must be a string or an integer")
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return _error(request_id, -32602, "params must be an object")
    try:
        return _handle_request(tools, request_id, method, params, session)
    except Exception:  # never let one request take the server down
        _log.exception("internal error handling %s", method)
        return _error(request_id, -32603, "internal error")


def handle_message(
    tools: EvidenceTools, message: Any, session: Session | None = None
) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Handle one decoded JSON-RPC message; ``None`` when nothing is to be sent.

    Batches: 2025-06-18 removed JSON-RPC batching, and this server negotiates it by
    default, so an array is an invalid request. Only a session that negotiated 2025-03-26
    (the one version that requires receiving batches) has its batches processed.
    """
    session = session or Session()
    if not isinstance(message, list):
        return _handle_one(tools, message, session)
    if session.protocol_version != "2025-03-26":
        return _error(None, -32600, "JSON-RPC batches are not supported by this protocol version")
    if not message:
        return _error(None, -32600, "invalid request: empty batch")
    responses = [
        (
            _error(None, -32600, "initialize must not be part of a batch")
            if isinstance(item, dict) and item.get("method") == "initialize"
            else _handle_one(tools, item, session)
        )
        for item in message
    ]
    return [r for r in responses if r is not None] or None


def _emit(stdout: IO[str], response: Any) -> None:
    """One message per line; ASCII-escaped JSON can never contain a raw newline."""
    line = json.dumps(response) + "\n"
    blocked = hasattr(signal, "pthread_sigmask")
    if blocked:  # a shutdown signal must not cut a message in half
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
    try:
        stdout.write(line)
        stdout.flush()
    finally:
        if blocked:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGINT})


def serve(tools: EvidenceTools, stdin: IO[bytes], stdout: IO[str]) -> None:
    """Serve until stdin reaches EOF. ``stdin`` is binary so only ``\\n`` splits messages."""
    session = Session()
    for raw in stdin:
        if not raw.strip():
            continue
        try:
            message = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            response: Any = _error(None, -32700, "parse error")
        else:
            response = handle_message(tools, message, session)
        if response is not None:
            _emit(stdout, response)


def _raise_shutdown(signum: int, _frame: Any) -> None:
    raise _Shutdown(signum)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hauntgraph-mcp", description=__doc__)
    parser.add_argument("--db", help="evidence DB (default: $HAUNTGRAPH_EVIDENCE_DB)")
    parser.add_argument(
        "--git-repo",
        help="Git repository used to confirm fix claims (default: $HAUNTGRAPH_GIT_REPO)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    protocol_out = sys.stdout
    sys.stdout = sys.stderr  # a stray print() in any library can no longer corrupt the protocol
    git_repo = args.git_repo if args.git_repo is not None else os.environ.get(ENV_GIT_REPO)
    if git_repo and not os.path.isdir(git_repo):
        print(
            f"hauntgraph-mcp: the git repository is not an existing directory "
            f"(git_repo={git_repo!r}, cwd={os.getcwd()!r})",
            file=sys.stderr,
        )
        return 2
    try:
        try:
            tools = EvidenceTools(args.db, git_repo=git_repo)
            tools.check_available()
        except StoreUnavailableError as exc:
            db = args.db or os.environ.get("HAUNTGRAPH_EVIDENCE_DB") or "<unset>"
            print(f"hauntgraph-mcp: {exc} (db={db!r}, cwd={os.getcwd()!r})", file=sys.stderr)
            return 2
        signal.signal(signal.SIGTERM, _raise_shutdown)
        signal.signal(signal.SIGINT, _raise_shutdown)
        try:
            serve(tools, sys.stdin.buffer, protocol_out)
        except _Shutdown:
            pass
        except BrokenPipeError:  # the client went away; do not fail at interpreter exit
            with contextlib.suppress(OSError):
                os.dup2(os.open(os.devnull, os.O_WRONLY), protocol_out.fileno())
        return 0
    finally:
        sys.stdout = protocol_out


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
