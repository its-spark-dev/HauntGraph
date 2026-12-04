# Architecture

Concise map of how HauntGraph is built. Terms follow the glossary in `.kiro/steering/50-glossary.md`.

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/hauntgraph/` | Python 3.11, FastAPI, Pydantic v2, SQLite. Sub-packages below. |
| `frontend/` | Vite, React 18, TypeScript, React Flow (`@xyflow/react`), TanStack Query. Investigation_Interface and Spectral_View. Playwright E2E in `frontend/e2e/`. |
| `.kiro/` | Specs, steering and hooks used to build the project. |
| `scripts/ci/` | Release gates (hygiene, no paid LLM, determinism, demo smoke). |
| `docs/`, `SUBMISSION/` | Documentation and submission material. |

## Backend packages

| Package | Role |
| --- | --- |
| `models/` | Pydantic records: Outcome_Contract, Contract_Condition, Execution_Claim, Observation, ToolInvocation, Verification_Finding, RunManifest. |
| `store/` | Evidence_Store on SQLite. Insert-only history with stable ULIDs. Verdict and alignment rows are appended, never updated. |
| `engine/` | Verification_Engine. Admissibility uses the logical clock only, aggregation is VIOLATION > INCONCLUSIVE > PENDING > VERIFIED, alignment is computed after the verdict, and `git_verify.py` is the Git verification guard for repair evidence. |
| `faultlab/` | Scenario_Runner and the `phantom_success` laboratory scenario: buggy, corrected and Kiro repair-target implementations, seeded fault injection, and the independent checker. Records are tagged as fixtures. |
| `orchestration/` | The Before/After vertical slice and the demo-arc builder. |
| `api/` | Read-mostly REST API (14 operations; no PUT, PATCH or DELETE). No route accepts an Observation, claim, verdict or provenance field from a client. See [`deployment-readiness.md`](./deployment-readiness.md) for the route list. |
| `cli/` | Developer_CLI: `evaluate`, `list-samples`, `verify-artifact`. See [`cli.md`](./cli.md). |
| `artifact/` | Confined local JSON artifact checker behind `verify-artifact`. |
| `mcp/` | Strictly read-only MCP_Server. See [`kiro-mcp.md`](./kiro-mcp.md). |

## Integrity rules that shape the design

- The verdict is computed from independent Observations only. The agent's self-report is an Execution_Claim and is never an input.
- Absence of evidence never produces VIOLATION. An open window gives PENDING, an expired window with no decisive Observation gives INCONCLUSIVE.
- Observation `source` is set by the independent checker on the server side. Observations carry a provenance MAC, and the UI shows verified or unverified provenance.
- Time has three domains (`capture_ts`, logical ingestion marker, display-only `audit_ts`). The engine never reads `audit_ts`, so verdicts are identical under the real-time and accelerated clocks.
- Repair evidence is `verified_git` only when the server confirms both commits, their ancestry and the stored source digests. Comparing two already-committed implementations stays `unverified`.
- Git confirmation shows that the source changed. The behavioural evidence is the independent retest verdict.

## Frontend

Hash-routed single-page app. Landing page runs the buggy and corrected scenarios against the backend. `#/compare/<id>` shows a stored before/after comparison with the Spectral_View, Reveal Reality walkthrough and an evidence inspector that opens any record by id. Design notes: [`visual-identity.md`](./visual-identity.md), [`design-review.md`](./design-review.md), [`accessibility.md`](./accessibility.md).

## Related

[`ci-and-gates.md`](./ci-and-gates.md), [`development.md`](./development.md), [`demo-arc.md`](./demo-arc.md).
