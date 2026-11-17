# HauntGraph — Judge Testing Instructions

> **STATUS: STUB (task 1.5).** The step details and the clean-clone commands
> are stubbed here; exact commands are finalized with the Makefile/scripts
> (task 1.3) and the hosted demo (tasks 1.6 / 19.1). URLs below are
> placeholders.

A judge has two independent ways to evaluate HauntGraph: the **hosted live
demo** (primary) and the **offline clean-clone path** (guaranteed fallback).
Either one on its own is sufficient to see the core Phantom_Success flow.

---

## Option A — Hosted live demo (primary)

1. Open the public demo URL: `TODO_PUBLIC_DEMO_URL`
   <!-- not yet provisioned; see SUBMISSION/deployment-target.md -->
2. Start a fresh **Phantom_Success** run. The demo executes a new, isolated,
   bounded run (new run identity, per-run temp report DB, real executed
   tool/checker code) and produces a live Outcome_Verdict.
3. Observe the arc: Reported Success (`status=success`) → independently
   computed **VIOLATION** → Spectral_View reveal of the **OVERCLAIM**.
4. Inspect the evidence: every node/edge resolves to a stored record
   (Observation, Execution_Claim, Contract_Condition, ToolInvocation,
   Verification_Finding) by stable id.
5. Honesty labels to look for: a `LIVE` vs `RECORDED` badge on each Execution,
   and a visible **"laboratory time, accelerated"** indicator on any
   accelerated public run (the executed code and committed reads are real; only
   the Observation_Window clock is accelerated).

> If the hosted demo is unavailable during judging, use Option B (offline) and
> the recorded walkthrough video (`TODO_YOUTUBE_VIDEO_URL`).

---

## Option B — Offline clean-clone path (fallback, fully reproducible)

Runs locally from a clean clone with **no paid LLM credentials**.

1. Clone the repository: `TODO_GITHUB_REPO_URL`
2. Set up and run the test suites from a fresh clone:
   <!-- TODO: finalize exact targets with task 1.3 Makefile/scripts -->
   - `make setup` — install backend + frontend dependencies.
   - `make test` — run backend + frontend test suites to completion
     (per-test pass/fail; no paid-LLM network call).
3. Run the Phantom_Success demo end to end:
   <!-- TODO: finalize `make demo` / scenario command with task 1.3 -->
   - Declare the contract, run the buggy scenario, evaluate, investigate, apply
     the fix, retest, and retrieve evidence via the CLI / MCP path.
4. Expected result on the buggy scenario: **Outcome_Verdict = VIOLATION** and
   **Claim_Alignment = OVERCLAIM** (Phantom_Success). After the fix + retest:
   **VIOLATION → VERIFIED**.
5. Determinism check: two separate clean-clone runs of the same Scenario +
   contract produce identical Outcome_Verdict values.

---

## What a judge should conclude

HauntGraph independently verifies whether a Reported Success matches the Verified
Outcome, backs every verdict with inspectable stored evidence, and demonstrates a
genuine fix-and-retest cycle — reproducibly, and without any paid LLM dependency.

> Placeholder URLs (`TODO_PUBLIC_DEMO_URL`, `TODO_GITHUB_REPO_URL`,
> `TODO_YOUTUBE_VIDEO_URL`) are filled in before final submission. Do not treat
> them as live.
