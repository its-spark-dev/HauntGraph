---
inclusion: fileMatch
fileMatchPattern: ['frontend/**/*.ts', 'frontend/**/*.tsx', 'frontend/**/*.css']
---

# Frontend Conventions — React / TypeScript / React Flow

## Tooling (configured in `frontend/package.json`)

- Vite + React 18 + TypeScript (strict). Build: `npm run build` (`tsc -b && vite build`).
- Lint: `npm run lint` (ESLint 9 flat config + `typescript-eslint`, `react-hooks`,
  `react-refresh`). Format: `npm run format` / `format:check` (Prettier).
- Data: **TanStack Query** (`@tanstack/react-query`) for fetching/caching.
- Graph: **React Flow** (`@xyflow/react`). E2E: Playwright in `frontend/e2e/` (`npm run e2e`).

## Code style

- TypeScript strict; no `any` for domain data — type the API responses. Prefer `type`/`interface`
  that mirror the backend record shapes (verdict, alignment, observation, finding, tool_invocation).
- Function components + hooks only. Keep data fetching in Query hooks, keep components presentational.
- Identifiers (stable ULIDs) render in a **monospace** face; prose uses the humanist sans.

## Evidence-first rendering (binds to the thesis)

- **Every visible element resolves to a real stored evidence id.** Never render a verdict,
  mismatch, or node that isn't backed by a record returned from the API.
- Graph: distinct node types for Execution, Execution_Claim, Observation, **ToolInvocation**, and
  Verification_Finding; edges are labeled; each node/edge maps to a stored record id.
- Show the `EvidenceClassification` label **adjacent** to each evidence item.
- Timeline is ordered by `capture_ts` ascending with ULID tie-break; late/untrusted events are
  shown but flagged and **never reordered**.

## Spectral_View — three distinct presentations (R7)

Derive every presentation from the stored Outcome_Verdict + Claim_Alignment + relationships:

- **OVERCLAIM / UNDERCLAIM** → evidence-backed mismatch highlight; the backing conditions,
  observations, nodes, edges, and findings are inspectable.
- **MATCH** → explicit "no verified mismatch" indication; highlight nothing as a contradiction.
- **NOT_ASSESSABLE** → explicit "insufficient or pending verification" indication, visually
  distinct from both MATCH and any mismatch.
- **Never convey state by color or label alone** — color is always paired with text + shape, and
  the backing nodes/edges/findings are revealed.
- PENDING with an open window shows PENDING — never a passed or failed outcome.
- Empty state (no claim/observation/finding) shows an explicit empty-state message and no inferred
  outcome.

## Halloween theming rule (anti-decoration guard)

Every Halloween visual element **binds to a verification state and changes with it** — it is not
static decoration. The metaphor→state map: phantom overlay = OVERCLAIM mismatch, haunting
intensity = verdict severity, flicker = rolled-back ToolInvocation, seance pulse = provisional
read, fog = NOT_ASSESSABLE. Removing the theme must leave verification meaning fully present.

## Accessibility

Text labels on all interactive elements; keyboard navigation to select Executions, Findings, and
graph nodes; honor reduced-motion (disable/reduce non-essential animation while preserving the
information each element conveys).
