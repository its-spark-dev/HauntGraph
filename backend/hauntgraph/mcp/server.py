"""Minimal stdio MCP server (newline-delimited JSON-RPC 2.0) for the read-only tools.

No third-party MCP SDK is required (the official SDK changed its server API between
1.x and 2.x; this server needs only ``initialize``, ``tools/list``, ``tools/call`` and
``ping``). Run with ``python -m hauntgraph.mcp`` or the ``hauntgraph-mcp`` script. The
evidence DB comes from ``HAUNTGRAPH_EVIDENCE_DB`` or ``--db``.

Only the five tools in :data:`hauntgraph.mcp.tools.TOOL_NAMES` are advertised, every
one carries ``readOnlyHint``, and ``tools/call`` for any other name is a read-only
error. stdout carries protocol messages only; diagnostics go to stderr.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import IO, Any

from hauntgraph.mcp.readonly import StoreUnavailableError
from hauntgraph.mcp.tools import MAX_LIST_LIMIT, TOOL_NAMES, EvidenceTools

SERVER_NAME = "hauntgraph-evidence"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"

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
        "description": "Stored before/after fix-retest comparison.",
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


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle_message(tools: EvidenceTools, message: Any) -> dict[str, Any] | None:
    """Handle one decoded JSON-RPC message; ``None`` for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "invalid request")
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}
    if "id" not in message:  # notification: no response
        return None
    if not isinstance(method, str) or not isinstance(params, dict):
        return _error(request_id, -32600, "invalid request")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {
            "protocolVersion": version if isinstance(version, str) else DEFAULT_PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOL_DEFINITIONS}
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str):
            return _error(request_id, -32602, "tool name is required")
        payload = tools.call_tool(name, params.get("arguments"))
        result = {
            "content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
            "structuredContent": payload,
            "isError": "error" in payload,
        }
    else:
        return _error(request_id, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(tools: EvidenceTools, stdin: IO[str], stdout: IO[str]) -> None:
    for line in stdin:
        if not line.strip():
            continue
        try:
            response = handle_message(tools, json.loads(line))
        except json.JSONDecodeError:
            response = _error(None, -32700, "parse error")
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hauntgraph-mcp", description=__doc__)
    parser.add_argument("--db", help="evidence DB (default: $HAUNTGRAPH_EVIDENCE_DB)")
    args = parser.parse_args(argv)
    try:
        tools = EvidenceTools(args.db)
    except StoreUnavailableError as exc:
        print(f"hauntgraph-mcp: {exc}", file=sys.stderr)
        return 2
    serve(tools, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
