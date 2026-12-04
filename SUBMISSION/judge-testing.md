# HauntGraph: judge testing instructions

HauntGraph is reviewed through a **local test build**. No public hosted deployment exists (see
[`docs/deployment-readiness.md`](../docs/deployment-readiness.md#decision)); the rules allow a website, a functioning demo or a
test build as access to the project (paraphrased from the
[Official Rules, "Testing"](https://kiroween.devpost.com/rules)). Everything runs on your machine with
no login, no paid LLM, no API key and no network access after dependencies install. Total time: about
5 minutes of setup, 3 minutes of walkthrough.

> Repo (public): `https://github.com/its-spark-dev/HauntGraph`. Release:
> [v1.0.0](https://github.com/its-spark-dev/HauntGraph/releases/tag/v1.0.0) (source release, no hosted
> deployment). Video: `https://youtu.be/H2okdHyFuZE`. The video is a
> recording of this local build; it is not the application. All data is laboratory fixture data.

## What was verified

These steps were run on 2026-12-04 in a fresh `git clone --no-local` of the committed `main` into a
temporary directory on macOS (arm64), with Python 3.11.14 and Node v22.23.5:

| Step | Result |
|---|---|
| `make setup` | passed, about 15 s |
| `make demo` | printed `RESULT: PASS` (buggy `VIOLATION`/`OVERCLAIM`, corrected `VERIFIED`/`MATCH`, fix evidence `unverified`) |
| `make demo-arc` | built the arc DB: BEFORE `VIOLATION/OVERCLAIM` at `833f198`, AFTER `VERIFIED/MATCH`, repair `verified_development_fix` / `verified_git`, git_confirmed true, retest `VERIFIED`; control `existing_impls_compared` / `unverified` |
| Backend (uvicorn) and frontend (`npm run dev`) on spare ports | `GET /health` returned `{"status":"ok"}`; `GET /fix-retest/<id>` returned `verified_git`; the Vite server returned HTTP 200; the API returned the CORS allow header for `http://localhost:5173` |
| MCP stdio handshake | `initialize` and `tools/list` returned server `hauntgraph-evidence` and its five read-only tools |
| `make test` | in the original clean-clone verification: backend `1180 passed`; frontend lint and build passed; about 45 s. Subsequent final backend verification: `1188 passed`. |
| `make ci-preflight-history` and `make ci-gates` | preflight PASS (full history, `833f198` and `3f6643e` present); hygiene (336 tracked files), no-paid-LLM, determinism and demo-smoke gates all PASS |

**Not verified in this pass:** a browser rendering of the pages (the Playwright specs in
`frontend/e2e/` cover that; they were not run here), `make backend-dev` on port 8000 (that port was
occupied on the test machine, so uvicorn was started directly on another port, which is the same app),
Windows. Linux targeted tests and GitHub Actions were verified separately afterward (see below).

### Final release verification (2026-12-04)

The final public `main` commit was [`890134627e408d689f8b4197ac172a86e05151cd`](https://github.com/its-spark-dev/HauntGraph/commit/890134627e408d689f8b4197ac172a86e05151cd). [GitHub Actions run 47412787828, attempt 2](https://github.com/its-spark-dev/HauntGraph/actions/runs/47412787828) completed successfully with all four jobs green:

| CI job | Result |
|---|---|
| Backend (lint + deterministic tests) | PASS; 1188 tests passed, no failures or skips |
| Frontend (lint, format, test, build) | PASS; 273 unit tests passed |
| clean_clone_repro_gate (RELEASE GATE) | PASS |
| three_minute_arc_gate (RELEASE GATE) | PASS |

Additional local checks reported for the final changes: `make ci-backend` passed with 1188 tests and no skips; `make ci-gates` and `make demo` passed. Targeted artifact and clock-backing tests passed in a Linux `python:3.11-slim` container (138 passed, 1 skipped because the container ran as root). This is **not** a claim of a complete Linux-container suite run. The final GitHub Actions run is the separate Linux CI verification.

A later docs-only commit, `cc089d7`, also passed all four jobs ([run 47414814387](https://github.com/its-spark-dev/HauntGraph/actions/runs/47414814387)).

The original clean-clone table above records the earlier verification pass, rather than retroactively claiming every step was rerun at the final commit. Browser rendering in that specific local pass, Windows compatibility, and non-local/network or FUSE filesystem behavior remain outside its verification scope. A previously observed intermittent SIGINT MCP shutdown test passed on rerun; no claim of zero future flakiness is made.

## 1. Prerequisites

- `git` with **full history** (do not use `--depth`). `make demo-arc` needs the real repair commits.
- **Python 3.11 or newer.** The Makefile prefers `python3.11` and falls back to `python3`. If your
  `python3` is older (macOS ships 3.9), install 3.11 first, for example `brew install python@3.11`.
- **Node 22 or newer** with npm (tested on v22.23.5).
- `make`.
- Free ports: 8000 (backend) and 5173 (frontend), or choose others as shown below.

## 2. Clone and set up

```bash
git clone https://github.com/its-spark-dev/HauntGraph hauntgraph
cd hauntgraph
make setup        # backend venv + pip install -e ".[dev]"; npm ci in frontend (about 15 s)
```

## 3. Quick proof, no servers: `make demo`

```bash
make demo
```

Expected: a Before/After summary and, on the last line, `RESULT: PASS`.

- Buggy implementation: `VERDICT VIOLATION`, `ALIGNMENT OVERCLAIM`. The agent claimed success, its tool
  call was `rolled_back`, and the independent checker recorded an `authoritative_negative`.
- Corrected implementation: `VERIFIED` / `MATCH`.
- `fix evidence: unverified (existing_impls_compared)`: two already-committed implementations were
  compared, so no Git proof is claimed. This is intentional.

The evidence DB path is printed (under your system temp dir). Nothing is written into the repository.

## 4. The full arc: `make demo-arc`

```bash
make demo-arc                 # add OVERWRITE=1 to rebuild; it refuses to overwrite otherwise
```

Expected output (ids differ on every run):

```
demo arc built
  BEFORE exe_...  VIOLATION/OVERCLAIM   source 6cd99ddb725e  commit 833f198
  AFTER  exe_...  VERIFIED/MATCH         source 10065f91b09f
  REPAIR rtt_...  verified_development_fix / verified_git git_confirmed=True retest=VERIFIED
  CONTROL rtt_... existing_impls_compared / unverified
  open: http://localhost:5173/#/compare/rtt_...
  manifest: .../backend/.hauntgraph-local/demo-arc.json
```

It writes `backend/.hauntgraph-local/demo-arc.sqlite3` and `demo-arc.json` (both gitignored). It fails
with a clear message on a shallow clone. The BEFORE run is the historical source at commit `833f198`
re-executed today with that commit's own code; the AFTER run is the repaired source. This is a
re-execution, not the original Kiro episode.

## 5. Start the apps

Use two terminals from the repository root.

**Terminal 1, backend** (default port 8000):

```bash
HAUNTGRAPH_EVIDENCE_DB="$PWD/backend/.hauntgraph-local/demo-arc.sqlite3" \
HAUNTGRAPH_GIT_REPO="$PWD" \
HAUNTGRAPH_LIMITS=unlimited \
make backend-dev
```

- `HAUNTGRAPH_EVIDENCE_DB` is the evidence DB the API reads. Use an absolute path (the server runs from
  `backend/`).
- `HAUNTGRAPH_GIT_REPO` lets the server confirm the repair in Git. Without it the repair comparison
  honestly reads `unverified`.
- `HAUNTGRAPH_LIMITS=unlimited` turns off the public-demo rate limits. It is for local use only.

**Terminal 2, frontend** (default port 5173):

```bash
make frontend-dev
```

The frontend calls `http://localhost:8000` unless `VITE_API_BASE_URL` is set.

**If port 8000 is taken**, run the backend directly on another port and point the frontend at it:

```bash
# Terminal 1
cd backend
HAUNTGRAPH_EVIDENCE_DB="$PWD/.hauntgraph-local/demo-arc.sqlite3" HAUNTGRAPH_GIT_REPO="$PWD/.." \
HAUNTGRAPH_LIMITS=unlimited ./.venv/bin/python -m uvicorn hauntgraph.api.app:app --port 8011
# Terminal 2
cd frontend
VITE_API_BASE_URL=http://localhost:8011 npm run dev
```

The backend allows the Vite dev origin `http://localhost:5173` for cross-origin calls by default, so keep
the frontend on 5173. For another frontend origin set `HAUNTGRAPH_CORS_ORIGINS`.

## 6. URLs to open

- `http://localhost:5173/#/` : the investigation landing page. You can run the buggy and corrected
  scenarios live (a fresh bounded run each time).
- `http://localhost:5173/#/compare/<fix_retest_id>` : the stored before/after comparison. The id is
  printed by `make demo-arc` (`REPAIR rtt_...`, also `repair.fix_retest_id` in `demo-arc.json`).
  `control.fix_retest_id` in the same file opens the unverified control.

## 7. Three-minute walkthrough

Follow [`docs/demo-arc.md`](../docs/demo-arc.md) (run of show with ids). Short form, on the
`#/compare/<id>` page:

1. **Reported Success.** The "Before" report says SUCCESS and labels it self-reported.
2. **Contradiction.** Beside it: VIOLATION, alignment OVERCLAIM.
3. **Rolled-back write.** Tool call attempt 1 `Rolled back`, no retry; the checker's authoritative
   negative (no committed row). Open the "Evidence records" section.
4. **Spectral View.** "Evidence-backed mismatch: OVERCLAIM". Press **Reveal Reality**. Each backing record
   opens by id.
5. **Inspect a finding.** Its Observation and Contract Condition open with classification labels.
6. **Fix and retest.** Git-verified development repair: `verified_git`, Git confirmed, all manifest
   equivalence fields Match.
7. **Verified Outcome.** "After" report VERIFIED + MATCH. Open the run manifests to see the commit
   references and source digests.
8. **Control.** Open the control comparison: two pre-existing implementations stay `unverified`.

Labels to look for: **RECORDED** (a stored comparison opened by id; the page says "Recorded replay.
Nothing is running"), **FIXTURE DATA** (laboratory data), **HISTORICAL SOURCE RE-EXECUTED TODAY**, and
**RECORDED KIRO IDE ACTIVITY / NOT LIVE EDITING** for the Kiro repair showcase. Also try
`http://localhost:5173/?halloween=off#/` for the plain theme, and keyboard-only navigation.

## 8. Kiro and MCP (optional, about 3 minutes)

The server is strictly read-only (five tools). To query it from Kiro, follow
[`docs/kiro-mcp.md`](../docs/kiro-mcp.md):

```bash
make mcp-demo-db       # writes backend/.hauntgraph-local/evidence.sqlite3 and prints the ids
```

Then create `.kiro/settings/mcp.json` with the content in that document (the file is intentionally
untracked). Without Kiro, you can check the server by hand:

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
| backend/.venv/bin/python -m hauntgraph.mcp --db backend/.hauntgraph-local/evidence.sqlite3 --git-repo .
```

Expected: server `hauntgraph-evidence` and the tools `list_executions`, `get_execution_evidence`,
`get_verdict`, `get_findings`, `get_fix_retest_comparison`.

The recorded Kiro IDE investigation (Wave 17, 2026-11-18) is written up with ids in
[`KIRO_USAGE.md`](../KIRO_USAGE.md). Those ids live in the author's local DB, not in a fresh clone.

## 9. Full test suites (optional)

```bash
make test        # backend pytest (1188 passed in final verification) + frontend lint + build
make ci-gates    # hygiene, no-paid-LLM, determinism and demo-smoke gates
cd frontend && npx playwright install chromium && npx playwright test e2e/three_minute_arc.spec.ts
```

The last command was not run in the verification pass above.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `make setup` says the interpreter is too old | Install Python 3.11+; ensure `python3.11` is on `PATH`. |
| `npm ci` or the dev server fails on tests with a Node error | Use Node 22 or newer. |
| `make demo-arc` fails a "shallow" or "missing commit" preflight | You cloned with `--depth`, or history was rewritten. Clone again with full history. |
| `make demo-arc` says the DB exists | Run `make demo-arc OVERWRITE=1`. |
| Port 8000 or 5173 already in use | Use the port-override block in section 5. Do not stop a program you do not recognise. |
| The page shows the backend as unavailable | Backend not running, or `VITE_API_BASE_URL` does not match its port. |
| The comparison shows `unverified` instead of `verified_git` | The backend was started without `HAUNTGRAPH_GIT_REPO`. Restart with it set to the repo root. |
| 429 or "at capacity" responses | Public-demo limits are on. Start the backend with `HAUNTGRAPH_LIMITS=unlimited` (local only). |
| `#/compare/<id>` says not found | The backend is reading a different DB. Check `HAUNTGRAPH_EVIDENCE_DB` points at the DB that printed that id. |
| Kiro shows the MCP server as failed | Kiro's working directory differs from the repo root (unverified assumption in `docs/kiro-mcp.md`); use absolute paths in `mcp.json`. |

## What a judge should conclude

HauntGraph independently verifies whether a Reported Success matches the Verified Outcome, backs every
verdict with inspectable stored evidence, separates a Git-verified repair from an unverified comparison,
and does so reproducibly without any paid LLM.
