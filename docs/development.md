# Development setup and commands

Moved from the README. For the judge workflow see [`SUBMISSION/judge-testing.md`](../SUBMISSION/judge-testing.md).

## Prerequisites

- **Python 3.11 or newer** (the backend declares `requires-python >= 3.11`). The Makefile prefers a `python3.11` interpreter and falls back to `python3`.
- **Node 22 or newer** with npm for the frontend tests (`vitest`/`jsdom` require Node >= 22.19; developed on Node 26). Node 20 LTS is enough only for frontend lint and build.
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

