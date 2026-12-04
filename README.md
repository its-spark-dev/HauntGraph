<div align="center">

<img src="./docs/assets/hauntgraph-banner.png"
     alt="HauntGraph — Independent outcome verification for AI agents"
     width="100%">

# HAUNTGRAPH

*Every success leaves a trace. Some are ghosts.*

**Independent outcome verification for AI agents.** HauntGraph detects when an agent reports success that independent evidence contradicts.

[![CI](https://github.com/its-spark-dev/HauntGraph/actions/workflows/ci.yml/badge.svg)](https://github.com/its-spark-dev/HauntGraph/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE) ![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB.svg) ![Node 22 / React + TypeScript](https://img.shields.io/badge/node%2022-React%20%2B%20TypeScript-61DAFB.svg) ![Kiroween 2026](https://img.shields.io/badge/Kiroween-2026-8A2BE2.svg)

[Demo](#demo) · [Quick Start](#quick-start) · [How It Works](#how-it-works) · [Documentation](#documentation)

<a href="https://youtu.be/H2okdHyFuZE"><img src="./docs/assets/landing.jpg" alt="HauntGraph landing page: Your AI said success. But did it really? Click to watch the demo video." width="860"></a>

<sub>Click the image to watch the demo video on YouTube. It is a still from the recording.</sub>

</div>

## Demo

- **Narrated demo video:** [youtu.be/H2okdHyFuZE](https://youtu.be/H2okdHyFuZE). It is a recording of the local build, not the live app.
- **Release:** [v1.0.0](https://github.com/its-spark-dev/HauntGraph/releases/tag/v1.0.0). This is a source release. There is no prebuilt executable and no hosted app.
- **Status:** there is no public hosted deployment. Public deployment is on hold (see [`docs/deployment-readiness.md`](./docs/deployment-readiness.md#decision)). Run the local build, as described in [Quick Start](#quick-start).

## The Problem

An AI agent or automated workflow says it succeeded. A tool returned 200, a message said "report persisted". Sometimes nothing was committed. That gap is **Phantom Success**: a success claim contradicted by independent verification. A self-report is not proof, so something other than the agent has to check.

## How It Works

1. **Declare a contract.** An Outcome_Contract lists testable postconditions, declared before evaluation.
2. **Run the Execution.** The Fault Lab runs a deterministic scenario with a seeded, transient persistence fault. The agent's own report is stored as an Execution_Claim.
3. **Observe independently.** A separate checker reads the report database and records Observations. The checker, not the agent, sets each Observation's source.
4. **Judge.** The Verification_Engine computes the Outcome_Verdict (`VERIFIED`, `VIOLATION`, `PENDING` or `INCONCLUSIVE`) from Observations only. Only then does it compare the claim with the verdict to produce a Claim_Alignment (`MATCH`, `OVERCLAIM`, `UNDERCLAIM` or `NOT_ASSESSABLE`).
5. **Inspect.** Every finding links to the stored Observations and conditions behind it. Open any record by id.

A claim never changes the verdict. A missing Observation never counts as a failure: an open window is `PENDING` and an expired one is `INCONCLUSIVE`. The scenarios are laboratory fixtures, not production data. Architecture detail is in [`docs/architecture.md`](./docs/architecture.md).

## Product Screenshots

All screenshots are stills from the demo recording of the local build, and all data is laboratory fixture data. The caption strip at the bottom of each image is part of the recording and states what is recorded.

![Before: the agent reported SUCCESS, the independent check says VIOLATION, alignment OVERCLAIM](./docs/assets/before-violation-overclaim.jpg)
*Before the repair: the agent reported SUCCESS and the independent check found no committed row. Verdict `VIOLATION`, alignment `OVERCLAIM`.*

![Independent observations and the rolled-back tool invocation](./docs/assets/independent-observations.jpg)
*Backing evidence: the `persist_report` attempt was rolled back, and two independent_checker Observations (one provisional negative, one authoritative negative) carry the stable ids behind the verdict.*

![Spectral View with the Reveal Reality walkthrough](./docs/assets/spectral-view.jpg)
*Spectral View and Reveal Reality: the untrusted claim beside the independent verdict, with links to the stored claim, observations, verdict and alignment records.*

![Recorded Kiro investigation and Git-confirmed repair](./docs/assets/recorded-kiro-repair.jpg)
*Recorded Kiro IDE repair, not live editing. The server confirms in Git that the source changed between `833f198` (before) and `c718726` (the commit the repaired run executed at); the recorded Kiro repair commit is `3f6643e`. That is not proof the behaviour is correct. The behavioural evidence is the independent retest.*

![Real git diff of the repair, 833f198 to 3f6643e](./docs/assets/repair-diff.jpg)
*The stored diff of `impl_kiro_repair_target.py` from `833f198` to `3f6643e`: the buggy agent swallowed the failure and reported success, the repaired one retries and reports truthfully.*

![After: VERIFIED and MATCH from an equivalent retest](./docs/assets/after-verified-match.jpg)
*After the repair: an equivalent retest (same task, contract, inputs, fault configuration and seed) gives `VERIFIED` and `MATCH`, shown with the Before run.*

![Control comparison that stays unverified](./docs/assets/control-unverified.jpg)
*Control: comparing two implementations that already existed has no Git-verified change, so it is shown as `unverified`, never as a verified fix.*

## Quick Start

**Prerequisites:** macOS or Linux, Python 3.11, Node 22, `make`, `git`.

Clone with **full history** (no `--depth`). `make demo-arc` verifies the real repair commits and needs it. The GitHub source ZIP has no history, so `make setup` and `make demo` work from it but `make demo-arc` does not.

```bash
git clone https://github.com/its-spark-dev/HauntGraph hauntgraph
cd hauntgraph
make setup        # backend venv + pip install -e ".[dev]"; npm ci in frontend (about 15 s)
make demo         # prints the Before/After summary; ends with "RESULT: PASS"
make demo-arc     # builds the Git-verified repair demo DB and prints a #/compare/<id> URL
```

Then start the backend and frontend in two terminals (defaults: backend 8000, frontend 5173):

```bash
HAUNTGRAPH_EVIDENCE_DB="$PWD/backend/.hauntgraph-local/demo-arc.sqlite3" \
HAUNTGRAPH_GIT_REPO="$PWD" \
HAUNTGRAPH_LIMITS=unlimited \
make backend-dev
```
```bash
make frontend-dev
```

If a port is taken, use the port-override steps in [`SUBMISSION/judge-testing.md`](./SUBMISSION/judge-testing.md). That file is the full judge workflow: URLs, walkthrough, MCP check and troubleshooting. No paid LLM, API key or network access is needed.

## Kiro Integration

HauntGraph was built with Kiro. Details and ids are in [`KIRO_USAGE.md`](./KIRO_USAGE.md).

- **Spec-driven development:** `.kiro/specs/hauntgraph-core/` holds requirements, design and tasks. Review of the spec caught four design defects before any engine code existed.
- **Steering:** six files in `.kiro/steering/` encode the evidence-integrity and clock-domain rules.
- **Hooks:** two definitions in `.kiro/hooks/`. The automatic PostFileSave trigger is **UNVERIFIED**. Runs were manual, and the one log there is a manual run of the hook's command.
- **MCP:** a strictly read-only evidence server ([`docs/kiro-mcp.md`](./docs/kiro-mcp.md)).
- **Recorded repair (Wave 17):** a Kiro IDE investigation through the MCP server led to a source repair, `833f198 -> 3f6643e`. This was **recorded**, not live. Git confirms the source change. The independent retest is the behavioural evidence.

## Architecture

- **Backend:** FastAPI, Pydantic v2, SQLite. The Evidence_Store is append-only, with immutable verdict history and a current-selection rule. Observations carry a provenance MAC. A Git verification guard decides whether repair evidence is `verified_git`.
- **Fault Lab:** deterministic scenarios with seeded fault injection and an independent checker. Records are tagged as fixtures.
- **Frontend:** Vite, React 18, TypeScript, React Flow, TanStack Query. Includes the Spectral_View.
- **Developer_CLI** ([`docs/cli.md`](./docs/cli.md)) and a read-only **MCP_Server** ([`docs/kiro-mcp.md`](./docs/kiro-mcp.md)).

Full description: [`docs/architecture.md`](./docs/architecture.md).

## Verification

CI runs on GitHub Actions ([workflow](https://github.com/its-spark-dev/HauntGraph/actions/workflows/ci.yml)):

- [Run 47412787828](https://github.com/its-spark-dev/HauntGraph/actions/runs/47412787828) on `8901346` passed all four jobs: backend (1188 tests), frontend (273 unit tests), `clean_clone_repro_gate` and `three_minute_arc_gate`.
- [Run 47414814387](https://github.com/its-spark-dev/HauntGraph/actions/runs/47414814387) on `cc089d7` (a docs-only commit) also passed.
- One MCP signal test flaked once on a runner and passed on rerun.

`make test` runs the backend and frontend checks and `make ci-gates` runs the four release gates (hygiene, no paid LLM, determinism, demo smoke). See [`docs/ci-and-gates.md`](./docs/ci-and-gates.md).

## Documentation

| Document | Contents |
| --- | --- |
| [`SUBMISSION/judge-testing.md`](./SUBMISSION/judge-testing.md) | Full judge workflow and troubleshooting |
| [`docs/demo-arc.md`](./docs/demo-arc.md) | Three-minute run of show with ids |
| [`docs/architecture.md`](./docs/architecture.md) | Packages, integrity rules, frontend |
| [`docs/cli.md`](./docs/cli.md) | `make demo` slice, `evaluate`, `verify-artifact`, exit codes, contract file format |
| [`docs/development.md`](./docs/development.md) | Prerequisites, setup, developer commands |
| [`docs/ci-and-gates.md`](./docs/ci-and-gates.md) | Workflows, observed runs, release gates |
| [`docs/kiro-mcp.md`](./docs/kiro-mcp.md) | Read-only Kiro MCP setup |
| [`KIRO_USAGE.md`](./KIRO_USAGE.md) | How Kiro was used, with ids |
| [`docs/deployment-readiness.md`](./docs/deployment-readiness.md) | Public deployment readiness, route list |
| [`docs/accessibility.md`](./docs/accessibility.md), [`docs/visual-identity.md`](./docs/visual-identity.md), [`docs/design-review.md`](./docs/design-review.md) | Accessibility and design |
| [`docs/submission-readiness.md`](./docs/submission-readiness.md), [`docs/release-decision.md`](./docs/release-decision.md) | Submission and release notes |
| [`SUBMISSION/`](./SUBMISSION/) | Judge testing instructions |
| [`LICENSE`](./LICENSE) | MIT |

**Prior art.** Outcome contracts, deterministic agent verification and evidence citations exist in other products, for example StateProof. HauntGraph adds a controlled failure execution, an interactive Spectral investigation, reproducible fault injection, an equivalent before/after comparison, and a recorded Kiro-assisted repair with retest.

## Limitations

- All data is laboratory fixture data, not production observations.
- No public hosted deployment.
- `make demo-arc` needs a full-history Git clone.
- The local-artifact path handling is POSIX-only.
- Browser tests run on Chromium only, and there was no real screen-reader pass.
- The PostFileSave hook auto-trigger is unverified.
- Kiro activity shown is recorded, not live.
- Comparisons without Git confirmation are shown as `unverified`, never as Git-verified.
- The in-process rate limiter assumes a single worker.

## License

[MIT](./LICENSE).
