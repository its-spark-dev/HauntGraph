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
* **No eviction.** Evidence is append-only and immutable, so a full store refuses new runs
  (`demo_storage_full`) instead of deleting old ones. Recovery means a fresh evidence DB.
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
* Existing API tests opt out via `tests/api_support.py`; `tests/test_public_demo_limits.py`
  passes explicit limits.
