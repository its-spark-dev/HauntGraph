# Continuous integration and release gates

Moved from the README and updated with the observed GitHub Actions results.

## Observed GitHub Actions runs

| Commit | Run | Result |
| --- | --- | --- |
| `8901346` | [run 47412787828](https://github.com/its-spark-dev/HauntGraph/actions/runs/47412787828) | All four jobs passed: backend (1188 tests), frontend (273 unit tests), `clean_clone_repro_gate`, `three_minute_arc_gate`. |
| `cc089d7` (docs-only) | [run 47414814387](https://github.com/its-spark-dev/HauntGraph/actions/runs/47414814387) | Passed. |

One MCP signal test flaked once on a runner and passed on rerun. It is recorded here rather than hidden.

## Workflows and gates

`.github/workflows/ci.yml` runs on every push and pull request with read-only permissions, no secrets and no external services (the network is used only to install dependencies). Jobs: **backend** (ruff, black `--check`, pytest with derandomized Hypothesis and a fixed seed; any failure, skip or xfail fails the job), **frontend** (Node 22: `npm ci`, lint, `format:check`, `npm test --if-present`, build) **clean_clone_repro_gate** (checkout with `fetch-depth: 0`, `make setup`, `make demo`, `make demo-arc` into a temp DB, `make ci-gates`, clean-tree check) and **three_minute_arc_gate** (full Playwright suite including the three-minute arc). `make ci-gates` runs `scripts/ci/run_all_gates.py`:

| Gate | What it enforces |
| ---- | ---------------- |
| Hygiene (`check_hygiene.py`) | `git ls-files` has no tracked virtualenvs, `node_modules`, build output, `__pycache__`/`.pyc`, SQLite/report DBs, `.env*` (except `.env.example`), `.hypothesis/`, private keys, common credential patterns, or files over 1 MB. One test file with fake secrets is allowlisted by exact path. |
| No paid LLM (`no_paid_llm_gate.py`) | No paid-LLM SDK in `pyproject.toml`, `package.json` or the lockfile; no such import or API-host string under `backend/hauntgraph`; the demo runs with credential variables removed and every socket call blocked, and must exit 0 with zero network attempts. |
| Determinism (`determinism_gate.py`) | Two fresh demo processes with fresh evidence DBs (manual and accelerated clock) must agree on every outcome field. Per-run ids and hashes derived from them are compared by structure, not value; accelerated-clock timestamps are excluded. The exclusions are documented in the script. |
| Demo smoke (`demo_smoke.py`) | The demo exits 0, prints `RESULT: PASS`, and reports buggy `VIOLATION`/`OVERCLAIM`, corrected `VERIFIED`/`MATCH`, equivalence true, fix evidence `unverified`. |

Run locally (needs `make setup` first): `make ci-gates` (all four gates), `make ci-hygiene`, `make ci-no-paid-llm`, `make ci-determinism`, `make ci-demo-smoke`, or `make ci` for backend + frontend + gates.

**Exploration mode.** Property tests are derandomized by default. The manual-only workflow `.github/workflows/pbt-exploration.yml` (Actions tab, "Run workflow", with an example count) sets `HAUNTGRAPH_PBT_EXPLORE=1` so Hypothesis draws new examples each run; `HAUNTGRAPH_PBT_EXAMPLES=N` overrides `max_examples`. Locally: `HAUNTGRAPH_PBT_EXPLORE=1 HAUNTGRAPH_PBT_EXAMPLES=500 backend/.venv/bin/pytest backend/tests -k properties`.

**Limits.** `fetch-depth: 0` is required for `demo-arc` (it needs the real repair commits and temporary worktrees); a shallow clone fails the preflight. The workflows ran on GitHub with the results above. Actions are pinned by major version tag, not commit SHA. The frontend job uses Node 22 because the frontend's `jsdom@31` test dependency does not run on Node 20 (the README's "Node 20 LTS or newer" is true for lint, format and build only). The determinism gate covers the demo slice, not every code path.

