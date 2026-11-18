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
        "backend/.hauntgraph-local/evidence.sqlite3",
        "--git-repo",
        "."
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

`--git-repo PATH` (fallback: `HAUNTGRAPH_GIT_REPO`) names the Git repository the server may
read to confirm fix evidence. It is resolved relative to the working directory and must be an
existing directory, otherwise the server exits with status 2 and a stderr message. Without it,
`get_fix_retest_comparison` reports `unverified` for a comparison that `GET /fix-retest/{id}`
(with the repository configured) reports as `verified_git`; it never reports a higher status
than it can confirm. Git is only read; the server stays strictly read-only.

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

## Repair demonstration flow (local only)

A third Phantom_Success implementation, `kiro_repair_target`
(`backend/hauntgraph/faultlab/impl_kiro_repair_target.py`), starts with the same bug as the
buggy one. It is selectable only locally (`hauntgraph evaluate --sample
phantom_success:kiro_repair_target`, `scripts/kiro_repair_demo.py`); the REST API rejects it.

1. Commit the code with the file unchanged, then `make kiro-repair-before`. It prints the
   execution id, verdict/alignment, `source_digest` and `change_reference`.
2. Ask Kiro (through this MCP server) to inspect the evidence and repair that one file.
3. Commit the repair, then `make kiro-repair-after`.
4. `make kiro-repair-compare BEFORE=<id> AFTER=<id>` (add `PROVE=1` to request proof). It
   posts the after run's recorded `change_reference` as the claimed commit.

**When `verified_git` can appear.** Each run records `change_reference` (the full HEAD sha)
only when `HAUNTGRAPH_GIT_REPO` is set by the server/driver and the implementation file is
tracked and byte-identical to HEAD at run time. The comparison is `verified_git` only if, in
addition, the before commit is a strict ancestor of the after commit, the trees differ, the
source digests differ, and the implementation file at each commit hashes to that run's
`source_digest`. The file path comes from the server's label registry, never from the client.

**When it cannot.** It stays `unverified` when the file was dirty, untracked or uncommitted at
run time (`change_reference` is `None`), when either run lacks a commit, when digests are
equal (re-execution), when the after commit is not a descendant, when a digest does not match
the file at its commit, or when the label is unknown. Git evidence shows a real code change;
whether the behaviour was fixed comes from the retest verdict.
