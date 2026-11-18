# HauntGraph Backend

The Python/FastAPI/Pydantic/SQLite backend for HauntGraph, an evidence-driven
outcome verification product for AI agents and automated workflows.

This directory currently holds the project skeleton (Task 1.1): the package
layout, dependency configuration, test harness, and lint/format config. Engine,
fault-lab, API, CLI, and MCP logic are implemented in later tasks.

## Setup (clean clone)

Requires Python 3.11+.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Test

```bash
pytest -q
```

## Lint and format

```bash
ruff check .
black --check .
```

## Public-demo limits (Task 15.2)

The API enforces sandbox limits by default (`HAUNTGRAPH_LIMITS=public_demo`). Setting
`HAUNTGRAPH_LIMITS=unlimited` disables them and is for local development only; any other
value fails at startup. Numbers live in `hauntgraph/api/limits.py`.

| Limit | Default | Rejection |
|---|---|---|
| Mutating requests per client per 60 s | 10 | 429 `rate_limited` + `Retry-After` |
| Other requests per client per 60 s (`/health` exempt) | 120 | 429 `rate_limited` + `Retry-After` |
| Concurrent scenario runs (non-blocking, never queued) | 2 | 503 `at_capacity` + `Retry-After` |
| Request body size | 4096 bytes | 413 `request_too_large` |
| Retained executions in the evidence DB | 200 | 503 `demo_storage_full` |
| Inputs | fixed scenario, `impl`/`fault` enums, seed 0..2^31-1, no extra fields | 400 / 404 |
| Client-supplied contracts (`POST /contracts`) | refused | 403 `fixture_only` |

* Clients are keyed by the socket peer (`request.client.host`). `X-Forwarded-For` is ignored
  unless the peer is listed in `HAUNTGRAPH_TRUSTED_PROXIES` (comma-separated). The limiter
  table holds at most 10,000 clients; when full of live clients, new clients are refused.
* **No eviction (ACCEPTED DESIGN DEVIATION).** The task text called for FIFO eviction of the
  oldest executions at the 200-execution cap. Maintainers approved refusing instead: at the
  cap, new runs get 503 `demo_storage_full`. Reason: evidence is append-only and immutable
  (verdicts, claims, observations and supersession history reference each other), so deleting
  old executions would destroy audit evidence and break replay.
* **Demo reset is operator-only.** To reset a full demo: stop the service, archive the file
  named by `HAUNTGRAPH_EVIDENCE_DB` (copy it somewhere safe), then delete or replace it with
  a fresh DB, and restart. No public destructive endpoint exists, and none may be added.
* Stale report-DB sweep: runs delete their own report DB; the sweep removes only crashed-run
  leftovers (UUID-named `.sqlite3` files, older than 10 minutes, regular files) directly
  under `<tmp>/hauntgraph/reports`. It runs at startup and at most once a minute on a run.
* Error bodies use the standard envelope with fixed text: no path, key, MAC or traceback.
  CORS headers are present on 413/429/500/503 (the guard and the catch-all 500 are middleware
  inside the CORS layer).
* **In-process only.** The limiter, capacity guard and retained-run count protect a single
  worker process. There is no cross-worker or cross-host protection, and the request body is
  buffered (bounded) without a read timeout. Do not deploy this publicly with several workers
  or without a fronting proxy that enforces its own limits, timeouts and TLS.
* **Public deployment is NOT authorized** until fronting-proxy protection (rate/size limits,
  TLS), request timeouts (slow-body clients are currently unhandled) and resource controls
  (memory, CPU, disk, worker count) have been reviewed.
* Report root: `HAUNTGRAPH_REPORTS_ROOT` (absolute path) overrides `<tmp>/hauntgraph/reports`;
  unset in production. `tests/conftest.py` gives each pytest session a private root, so
  concurrent pytest runs never count, sweep or delete each other's report DBs. The sweep is
  still confined to UUID-named regular files directly under whichever root is in use.
* Existing API tests opt out via `tests/api_support.py`; `tests/test_public_demo_limits.py`
  passes explicit limits.

## Read-only MCP server (Task 17.1)

`hauntgraph-mcp` (or `python -m hauntgraph.mcp`) serves five read-only tools over stdio:
`list_executions`, `get_execution_evidence`, `get_verdict` (`{current, history}`),
`get_findings` and `get_fix_retest_comparison`. The evidence DB comes from
`HAUNTGRAPH_EVIDENCE_DB` (or `--db`). The file is opened with SQLite `mode=ro` plus
`PRAGMA query_only`, so the server cannot write even through a bug, and it never creates a
store. Unknown ids return `{"found": false, ...}` with empty collections; malformed ids return
`{"error": {"code": "invalid_identifier", ...}}`. Responses reuse the REST API's projections
(no MAC tags, keys or paths). The transport is a small built-in JSON-RPC stdio server, so no
MCP SDK is needed. Registering it in Kiro is task 17.2.

## Fix-retest completion gate (Task 13.3)

`retest_outcome` is VERIFIED only when the retest's current verdict (greatest
`evaluation_time`) is VERIFIED and the run has a start, an end and at least one observation
visible to that verdict (active, trusted timestamp, `capture_ts <= evaluation_time`,
`ingestion_seq <= seq_cutoff`); otherwise a VERIFIED verdict is downgraded to INCONCLUSIVE
and other verdicts pass through. The end is the execution's recorded `end_ts` (Task 13.4, below).
The verdict's `evaluation_time` is never a substitute: an execution with no `end_ts` is
incomplete and yields INCONCLUSIVE ("end timestamp (execution not recorded as completed)").
The end must not precede the start, and the verdict must not predate the end. Tests:
`tests/test_fix_retest_completion_evidence.py`.

**Old databases:** executions stored before Task 13.4 have `end_ts = NULL`. As a retest
("after") side they now report `retest_outcome = INCONCLUSIVE`, not VERIFIED. Re-run the
scenario to get a completed execution. There is no backfill, because completion time cannot
be reconstructed.

### Execution completion (`execution.end_ts`, Task 13.4)

`run_single_implementation` (and the vertical slice) read the run clock's logical time the
moment the agent's `run()` returns, before the independent checker and the evaluation, and
write it with `EvidenceRepository.complete_execution` in the same `write_transaction` as the
claim. Per case:

- buggy run (claims success): completes when `run()` returns, so `end_ts` equals the start;
- corrected success: completes after the logical retry backoff;
- corrected deadline-expired (zero attempts, truthful failure): completes when the agent returns;
- a tool exception caught by the agent (failure claim): completes like any returned run;
- `run()` itself raising: no completion is recorded, `end_ts` stays NULL and the error
  propagates (the run is incomplete);
- `verify-artifact`: no agent run, hence no completion event; `end_ts` stays NULL.

`complete_execution` is the only mutation of an `execution` row: one guarded
`UPDATE ... SET end_ts = ? WHERE id = ? AND end_ts IS NULL`. It rejects an unknown execution,
a naive time, `end_ts < start_ts` and any second write (`ExecutionCompletionError`). No
provenance MAC covers `execution.end_ts` (the MAC covers Observation fields only), so the MAC
is unchanged. Under the manual clock the evaluation can share the completion instant (nothing
advances between the agent returning and the checker), so `end_ts <= evaluation_time`; the two
are separate captures. Tests: `tests/test_execution_end_ts.py`.
