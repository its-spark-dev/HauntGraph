# HauntGraph

An evidence-driven outcome forensics lab for AI agents. Verify reported success, investigate hidden failures, and prove fixes.

HauntGraph investigates the gap between a **Reported Success** (what an AI agent or automated workflow *claims* happened) and a **Verified Outcome** (what can be independently observed and checked against a declared contract). It surfaces **Phantom Success** — a success claim contradicted by independent evidence — as an evidence-backed **OVERCLAIM**.

Built for the Kiroween 2026 Hackathon (Costume Contest). The core demonstration runs **without any paid LLM API access** and is reproducible from a clean clone.

## Repository layout

| Path        | Contents                                                        |
| ----------- | --------------------------------------------------------------- |
| `backend/`  | Python / FastAPI / Pydantic v2 / SQLite engine, store, CLI, MCP |
| `frontend/` | Vite + React + TypeScript + React Flow Investigation Interface  |
| `.kiro/`    | Kiro spec-driven workflow: specs, steering, and hooks           |

## Prerequisites

- **Python 3.11 or newer** (the backend declares `requires-python >= 3.11`). The Makefile prefers a `python3.11` interpreter and falls back to `python3`.
- **Node 20 LTS or newer** with npm (Vite 6 / React 18; developed on Node 26).
- `make` (standard on macOS and Linux).

No paid LLM credentials, API keys, or external accounts are required to set up, test, or run the core demonstration. None of the Makefile targets make a paid-LLM network call.

## Clean-clone setup

From the repository root, after cloning:

```bash
# 1. Install all dependencies (creates backend venv + installs; npm ci in frontend)
make setup

# 2. Run both test suites to completion (backend pytest + frontend lint + build)
make test
```

`make setup` is idempotent: it reuses an existing `backend/.venv` and reinstalls dependencies, and `npm ci` installs the frontend reproducibly from the committed `frontend/package-lock.json`. Running `make setup` on a fresh clone creates the virtualenv the first time.

`make test` runs the backend `pytest` suite **and** the frontend lint + production build to completion, then prints a per-suite PASS/FAIL summary. A failure in one suite does not hide the other.

## Developer commands

| Command            | What it does                                                                           |
| ------------------ | -------------------------------------------------------------------------------------- |
| `make setup`       | Create the backend venv + `pip install -e ".[dev]"`; `npm ci` in the frontend.         |
| `make test`        | Run backend `pytest` and frontend lint + build; report per-suite pass/fail.            |
| `make backend-dev` | Run the FastAPI dev server (`uvicorn`, port 8000).                                      |
| `make frontend-dev`| Run the Vite dev server (port 5173).                                                   |
| `make e2e`         | Run the Playwright E2E check (lists tests until the app server exists).                |
| `make demo`        | Run the Phantom_Success Before/After vertical slice (backend only; see below).         |
| `make clean`       | Remove the backend venv and frontend build output.                                     |

Run `make help` to list the targets.

## Run the vertical slice

```bash
make demo
# or, without make:
cd backend && ./.venv/bin/python -m hauntgraph.orchestration.phantom_success_slice \
    [--db PATH] [--clock manual|accelerated] [--json PATH|-] [--overwrite]
```

This runs the real buggy and corrected Phantom_Success agents against isolated per-run SQLite report DBs, records independent Observations with the real checker, evaluates the verdict engine, and prints a Before/After summary read back from the Evidence_Store (buggy: `VIOLATION` / `OVERCLAIM`; corrected: `VERIFIED` / `MATCH`). It uses no LLM and no network. All data is laboratory fixture data. The comparison is of two already-committed implementations, so fix evidence is reported as `unverified`, not `verified_git`.

The Evidence DB is a NEW file and is **retained** so you can inspect it. By default it is written to `<system temp dir>/hauntgraph/slices/phantom_success_<time>_<id>.sqlite3` (the path is printed). An existing `--db` path is refused unless you pass `--overwrite`. `--json -` writes the JSON result to stdout (summary goes to stderr). The command exits non-zero if the outcomes computed from the stored evidence differ from the expected ones. Extra arguments can be passed to `make demo` with `make demo DEMO_ARGS="--clock accelerated --json out.json"`.

## License

[MIT](./LICENSE).
