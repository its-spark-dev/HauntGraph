---
inclusion: always
---

# HauntGraph — Project Overview and Thesis

HauntGraph is an evidence-driven developer tool that investigates the gap between a
**Reported Success** (what an AI agent / tool-calling system / automated workflow *claims*
happened) and a **Verified Outcome** (what can be independently observed and checked against
a declared contract). The failure mode it exists to expose is **Phantom Success**: a success
claim that is contradicted by independent verification.

It is a Kiroween 2026 Costume Contest submission. The five official dimensions are weighted
20% each: Potential Impact, Technological Implementation (authentic Kiro usage), Design,
Innovation/Idea, Presentation. Because Design + Presentation are 40% of the score, the
**functional Halloween UI, the Spectral_View, and the visual design are on the critical path**,
not a post-backend afterthought. A correct backend without a compelling functional UI is NOT a
competition-ready fallback.

## Stack (binding constraints — do not substitute)

- **Backend:** Python ≥ 3.11, FastAPI, Pydantic v2, SQLite, `python-ulid`. Package root is
  `backend/hauntgraph/` with sub-packages `models/`, `store/`, `engine/`, `faultlab/`, `api/`,
  `cli/`, `mcp/`.
- **Frontend:** Vite + React 18 + TypeScript + React Flow (`@xyflow/react`) + TanStack Query.
  Lives in `frontend/`. E2E via Playwright in `frontend/e2e/`.
- **CLI:** small Python CLI under `hauntgraph/cli/`.
- **MCP:** strictly **read-only** tools for this release. No write-capable MCP tool ships.

## Core demonstration constraints

- The core demonstration MUST function with **no paid LLM API access**.
- Everything MUST be reproducible from a **clean clone** (`make setup && make test`).
- No synthetic fixture may be presented as a real-world production observation; Scenario-produced
  records are tagged `is_fixture=1`.
- Determinism: the same Scenario + contract + seed produces an identical Outcome_Verdict across
  clean-clone runs. This is a release gate (Task 20.1).

## The one spine that must be excellent

A single end-to-end Phantom_Success flow: declare a contract → run the buggy scenario (seeded
transient persistence fault) → record claim + ToolInvocations + independent Observations +
manifest → engine evaluates → **VIOLATION + OVERCLAIM** → inspect every piece of backing
evidence by stable id. Build this correct-by-construction; the four mandatory corrections are
front-loaded before the engine is completed.
