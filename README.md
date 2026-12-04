# HauntGraph

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

> **Every success leaves a trace. Some are ghosts.**

HauntGraph is an evidence-driven outcome forensics lab for AI agents. An agent says it succeeded.
HauntGraph checks what actually happened with an independent checker, shows the gap as a ghost over
the evidence (the **Spectral View**), lets you open every backing record by id, and proves a repair
in Git. It surfaces **Phantom Success**, a success claim contradicted by independent evidence, as an
evidence-backed **OVERCLAIM**. The verdict is computed from independent Observations only; the
agent's own report is never an input. Absence of evidence is never treated as failure.

Built for the Kiroween 2026 Hackathon (**Costume Contest**). The core demonstration runs **without any
paid LLM, API key or network access** and is reproducible from a clean clone. All data is laboratory
fixture data, not production observations.

| | |
|---|---|
| Demo video (recording of the local build, not the app) | `<<YOUTUBE_URL>>` (owner fills in after upload) |
| Public demo | none: **PUBLIC DEPLOYMENT HOLD**, see [`SUBMISSION/deployment-target.md`](./SUBMISSION/deployment-target.md). Judges use the local test build. |
| Judge testing instructions | [`SUBMISSION/judge-testing.md`](./SUBMISSION/judge-testing.md) |
| How Kiro was used | [`KIRO_USAGE.md`](./KIRO_USAGE.md) and the committed [`.kiro/`](./.kiro/) (specs, steering, hooks) |
| Kiro MCP setup (read-only) | [`docs/kiro-mcp.md`](./docs/kiro-mcp.md) |
| Three-minute run of show | [`docs/demo-arc.md`](./docs/demo-arc.md) |
| License | [MIT](./LICENSE) |

## Quick start for judges

Needs Python 3.11+, Node 22+, `make`, and `git` with **full history** (no `--depth`).

```bash
git clone https://github.com/its-spark-dev/HauntGraph hauntgraph && cd hauntgraph
make setup       # about 15 s
make demo        # prints the Before/After summary; ends with "RESULT: PASS"
make demo-arc    # builds the Git-verified repair demo DB and prints a #/compare/<id> URL
```

Then start the backend and frontend and open the printed URL: see
[`SUBMISSION/judge-testing.md`](./SUBMISSION/judge-testing.md) (ports, environment variables,
walkthrough, troubleshooting). Those steps were run in a fresh clone on 2026-12-04; see that file for
exactly what was and was not verified.

## What it adds, and prior art

Outcome contracts, deterministic agent verification, evidence citations, timeline inspection and imported
runs already exist in other products, for example StateProof. HauntGraph does not claim to have
invented outcome verification. It adds: (1) an actual controlled failure execution, (2) an interactive
Spectral investigation of the evidence, (3) reproducible fault injection, (4) an equivalent before/after
execution comparison, and (5) a real, recorded Kiro-assisted repair and retest.

## Kiro usage in brief

- **Specs:** `.kiro/specs/hauntgraph-core/` (requirements, design, tasks). Review caught four design defects before any engine code existed.
- **Steering:** six files in `.kiro/steering/` encode the evidence-integrity and clock-domain rules.
- **Hooks:** two definitions in `.kiro/hooks/`. The automatic PostFileSave trigger is **UNVERIFIED**; the one log there is a manual run of the hook's command.
- **MCP:** a read-only evidence server. A recorded Kiro IDE investigation through it (2026-11-18) led to a real fix, then a Kiro sub-agent repair `833f198 -> 3f6643e`, confirmed `verified_git`. These are **recorded** episodes, not live editing.
- Details with ids: [`KIRO_USAGE.md`](./KIRO_USAGE.md).

Judge-facing limits: GitHub Actions results are UNVERIFIED (never observed on GitHub), the demo video is a recording of the local build, and the repair demonstration covers one local-only target file.

## Repository layout

| Path        | Contents                                                        |
| ----------- | --------------------------------------------------------------- |
| `backend/`  | Python / FastAPI / Pydantic v2 / SQLite engine, store, CLI, MCP |
| `frontend/` | Vite + React + TypeScript + React Flow Investigation Interface  |
| `.kiro/`    | Kiro spec-driven workflow: specs, steering, and hooks           |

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

## Run the vertical slice

```bash
make demo
# or, without make:
cd backend && ./.venv/bin/python -m hauntgraph.orchestration.phantom_success_slice \
    [--db PATH] [--clock manual|accelerated] [--json PATH|-] [--overwrite]
```

This runs the real buggy and corrected Phantom_Success agents against isolated per-run SQLite report DBs, records independent Observations with the real checker, evaluates the verdict engine, and prints a Before/After summary read back from the Evidence_Store (buggy: `VIOLATION` / `OVERCLAIM`; corrected: `VERIFIED` / `MATCH`). It uses no LLM and no network. All data is laboratory fixture data. The comparison is of two already-committed implementations, so fix evidence is reported as `unverified`, not `verified_git`.

The Evidence DB is a NEW file and is **retained** so you can inspect it. By default it is written to `<system temp dir>/hauntgraph/slices/phantom_success_<time>_<id>.sqlite3` (the path is printed). An existing `--db` path is refused unless you pass `--overwrite`. `--json -` writes the JSON result to stdout (summary goes to stderr). The command exits non-zero if the outcomes computed from the stored evidence differ from the expected ones. Extra arguments can be passed to `make demo` with `make demo DEMO_ARGS="--clock accelerated --json out.json"`.

## Developer CLI

Evaluate a supported laboratory sample and print its independently verified outcome (no LLM, no network):

```bash
cd backend && ./.venv/bin/python -m hauntgraph.cli evaluate --sample phantom_success:buggy
# or, after `pip install -e .`: hauntgraph evaluate --sample phantom_success:corrected --format json
hauntgraph list-samples
```

Options: `--sample ID` (`phantom_success:buggy` or `phantom_success:corrected`), `--contract NAME[@VERSION]` (default: the sample's `phantom_success.report_persisted@1`), `--fault on|off`, `--seed N`, `--db PATH`, `--overwrite`, `--json PATH|-`, `--format text|json`. The output separates what the agent **reported** (an untrusted self-report) from what was **verified** by the independent checker (Outcome_Verdict, Claim_Alignment, observations, findings and their evidence ids), then lists every persisted record id. The CLI has no option to supply observations, claims, verdicts or provenance, and no Git proof is involved. The evidence DB is a NEW file, retained under `<system temp dir>/hauntgraph/cli/` by default; `--db` is operator input on the local command line only.

| Exit code | Meaning |
| --- | --- |
| 0 | A verdict was produced and printed (`VERIFIED`, `VIOLATION`, `PENDING` or `INCONCLUSIVE`). The CLI reports a verification result, not pass/fail of the target, so the buggy sample prints `VIOLATION` / `OVERCLAIM` and exits 0. |
| 1 | Unexpected internal error (no verdict). |
| 2 | Usage error or unsupported sample (no verdict). |
| 3 | Missing, unknown or invalid contract (no verdict). |
| 4 | Environment unavailable: report DB cannot be created, or the evidence DB path is unwritable or exists without `--overwrite` (no verdict). |

With `--format json`, errors are also JSON on stderr (`{"error": {"code", "message", ...}}`) and stdout stays empty.

### Verify your own JSON artifact

`verify-artifact` checks ONE local JSON file against a small contract you declare, through the same verdict engine as the samples (no LLM, no network, no code execution). It is a **local developer capability only**: it is not part of the REST API and not available in the public demo.

```bash
cd backend
cat > /tmp/contract.json <<'EOF2'
{"name": "build-report", "version": "1", "conditions": [
  {"observable_source": "artifact:json", "predicate": {"operator": "exists"}},
  {"observable_source": "artifact:/status", "predicate": {"operator": "equals", "expected": "ok"}},
  {"observable_source": "artifact:/metrics/coverage", "predicate": {"operator": "greater_than", "expected": 80}}
]}
EOF2
./.venv/bin/python -m hauntgraph.cli verify-artifact --artifact /tmp/report.json \
  --contract-file /tmp/contract.json --allow-root /tmp [--claim success|failure]
```

Options: `--artifact PATH`, `--contract-file PATH`, `--allow-root DIR` (default: current directory), `--claim success|failure` (optional, untrusted), `--max-bytes N` (default 262144, hard maximum 1048576), `--db PATH`, `--overwrite`, `--json PATH|-`, `--format text|json`. There are no options for observations, provenance, verdicts or `is_fixture`.

- **Contract file**: `name`, `version` and `conditions` (each `observable_source`, `predicate {operator, expected}`, optional `observation_window_ms`, optional `required`, default true; unknown keys are rejected). Sources: `artifact:json` (the file is valid UTF-8 JSON; operator `exists`) and `artifact:/json/pointer` (an RFC 6901 pointer). For pointers, `exists`/`not_exists` check presence; `equals`/`not_equals`/`greater_than`/`less_than` compare against `expected` (numbers numerically, strings and booleans by equality). A type mismatch makes `equals`/`greater_than`/`less_than` fail, not error. Full JSON Schema is out of scope. At least one condition must be required.
- **Confinement**: both files must be regular files whose symlink-resolved path lies inside `--allow-root` and within the size limit. This is checked with `stat` before anything is opened. Symlinks that escape the root, directories, FIFOs, devices, URLs, NUL bytes and oversized files are rejected without being read. The read itself is bounded and re-checked against the opened file.
- **Semantics**: the file is static local state read once at the end of each observation window, so a failed condition is an authoritative negative. An artifact that is not valid JSON (including NaN/Infinity constants and duplicate object keys) fails only an explicit `artifact:json` validity condition; every pointer condition becomes INCONCLUSIVE (`checker_error`) because it cannot be observed. Without `--claim` no claim exists: `Claim_Alignment` is `NOT_ASSESSABLE` and the verdict is still computed. A claim never changes the verdict. Artifact values are never stored; the evidence DB holds hashes and fixed notes only. No Git proof is involved.
- **Toggle**: `HAUNTGRAPH_LOCAL_ARTIFACTS=off` disables the command (exit 6). `evaluate` and `list-samples` are unaffected.

`verify-artifact` uses the exit codes above, with these differences and additions:

| Exit code | Meaning for `verify-artifact` |
| --- | --- |
| 3 | The contract file is missing, invalid, out of scope, oversized, or uses an unsupported source, operator or pointer. |
| 5 | The artifact was rejected before any read: missing, oversized, out of scope, not a regular file, unreadable, traversal or symlink escape. No verdict. |
| 6 | Capability disabled (`HAUNTGRAPH_LOCAL_ARTIFACTS=off`). No verdict. |

## Continuous integration & release gates
`.github/workflows/ci.yml` runs on every push and pull request with read-only permissions, no secrets and no external services (the network is used only to install dependencies). Jobs: **backend** (ruff, black `--check`, pytest with derandomized Hypothesis and a fixed seed; any failure, skip or xfail fails the job), **frontend** (Node 22: `npm ci`, lint, `format:check`, `npm test --if-present`, build) **clean_clone_repro_gate** (checkout with `fetch-depth: 0`, `make setup`, `make demo`, `make demo-arc` into a temp DB, `make ci-gates`, clean-tree check) and **three_minute_arc_gate** (full Playwright suite including the three-minute arc). `make ci-gates` runs `scripts/ci/run_all_gates.py`:

| Gate | What it enforces |
| ---- | ---------------- |
| Hygiene (`check_hygiene.py`) | `git ls-files` has no tracked virtualenvs, `node_modules`, build output, `__pycache__`/`.pyc`, SQLite/report DBs, `.env*` (except `.env.example`), `.hypothesis/`, private keys, common credential patterns, or files over 1 MB. One test file with fake secrets is allowlisted by exact path. |
| No paid LLM (`no_paid_llm_gate.py`) | No paid-LLM SDK in `pyproject.toml`, `package.json` or the lockfile; no such import or API-host string under `backend/hauntgraph`; the demo runs with credential variables removed and every socket call blocked, and must exit 0 with zero network attempts. |
| Determinism (`determinism_gate.py`) | Two fresh demo processes with fresh evidence DBs (manual and accelerated clock) must agree on every outcome field. Per-run ids and hashes derived from them are compared by structure, not value; accelerated-clock timestamps are excluded. The exclusions are documented in the script. |
| Demo smoke (`demo_smoke.py`) | The demo exits 0, prints `RESULT: PASS`, and reports buggy `VIOLATION`/`OVERCLAIM`, corrected `VERIFIED`/`MATCH`, equivalence true, fix evidence `unverified`. |

Run locally (needs `make setup` first): `make ci-gates` (all four gates), `make ci-hygiene`, `make ci-no-paid-llm`, `make ci-determinism`, `make ci-demo-smoke`, or `make ci` for backend + frontend + gates.

**Exploration mode.** Property tests are derandomized by default. The manual-only workflow `.github/workflows/pbt-exploration.yml` (Actions tab, "Run workflow", with an example count) sets `HAUNTGRAPH_PBT_EXPLORE=1` so Hypothesis draws new examples each run; `HAUNTGRAPH_PBT_EXAMPLES=N` overrides `max_examples`. Locally: `HAUNTGRAPH_PBT_EXPLORE=1 HAUNTGRAPH_PBT_EXAMPLES=500 backend/.venv/bin/pytest backend/tests -k properties`.

**Limits.** `fetch-depth: 0` is required for `demo-arc` (it needs the real repair commits and temporary worktrees); a shallow clone fails the preflight. GitHub Actions results are UNVERIFIED until a real run is observed. The workflows have not been run on GitHub; they were only validated locally (YAML parsing and structural tests, and by running each step's command on a developer machine). Actions are pinned by major version tag, not commit SHA. The frontend job uses Node 22 because the frontend's `jsdom@31` test dependency does not run on Node 20 (the README's "Node 20 LTS or newer" is true for lint, format and build only). The determinism gate covers the demo slice, not every code path.

## License

[MIT](./LICENSE).
