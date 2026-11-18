# Connecting Kiro to the HauntGraph evidence store (read-only MCP)

The MCP server exposes five read-only tools over a local evidence DB:
`list_executions`, `get_execution_evidence`, `get_verdict`, `get_findings`,
`get_fix_retest_comparison`. There is no write-capable tool, and the SQLite file is opened
with `mode=ro` plus `PRAGMA query_only`.

## 1. Create the demo evidence DB

From the repository root (after `make setup`):

```sh
make mcp-demo-db
```

This runs the real buggy and corrected `phantom_success` scenarios and one `POST /fix-retest`
comparison, writes `backend/.hauntgraph-local/evidence.sqlite3` (gitignored) and prints the two
execution ids and the `fix_retest_id`. It refuses to overwrite an existing DB; use
`make mcp-demo-db OVERWRITE=1` to replace it.

## 2. Workspace MCP config

Create `.kiro/settings/mcp.json` in the workspace root with exactly this content:

```json
{
  "mcpServers": {
    "hauntgraph-evidence": {
      "command": "backend/.venv/bin/python",
      "args": [
        "-m",
        "hauntgraph.mcp",
        "--db",
        "backend/.hauntgraph-local/evidence.sqlite3"
      ],
      "autoApprove": [
        "list_executions",
        "get_execution_evidence",
        "get_verdict",
        "get_findings",
        "get_fix_retest_comparison"
      ]
    }
  }
}
```

No credentials or environment variables are needed. `autoApprove` lists only the five read-only
tools.

## Assumption: working directory (unverified)

All paths above are relative to the repository root. This assumes Kiro launches stdio MCP
servers with the **workspace root as the current working directory**. That has not been observed
yet. If Kiro uses another directory, the server exits with status 2 and writes a message such as
`hauntgraph-mcp: the evidence store does not exist (db='backend/.hauntgraph-local/evidence.sqlite3', cwd='...')`
to stderr (and nothing to stdout). The client will then show the server as failed to start.

## Checking the command by hand

From the repository root this starts and waits for JSON-RPC on stdin (Ctrl-D exits 0):

```sh
backend/.venv/bin/python -m hauntgraph.mcp --db backend/.hauntgraph-local/evidence.sqlite3
```

Run from any other directory with the same relative paths it fails with the stderr message above.

The server speaks MCP protocol version 2025-06-18 (also accepts 2025-03-26 and 2024-11-05) over
newline-delimited stdio.
