---
inclusion: always
---

# Glossary — Canonical System Names

Use these exact names in code identifiers, docs, and UI copy. Consistent naming is part of the
spec contract; do not invent synonyms.

## Subsystems

- **HauntGraph** — the whole system.
- **Verification_Engine** — evaluates an Execution against an Outcome_Contract from Observations,
  producing an Outcome_Verdict and a Claim_Alignment.
- **Evidence_Store** — persists Observations, Execution_Claims, Contract_Conditions, and
  Verification_Findings with stable ids and timestamps (SQLite).
- **Fault_Lab** / **Scenario_Runner** — executes isolated, deterministic scenarios incl. controlled
  fault injection and records claims/observations.
- **Investigation_Interface** / **Spectral_View** — the web UI and its mismatch-revealing mode.
- **Developer_CLI** — Python CLI to evaluate a supported Execution against a contract.
- **MCP_Server** — strictly read-only Model Context Protocol server exposing real evidence/verdicts.

## Core records

- **Outcome_Contract** — named, versioned set of 1–100 Contract_Conditions declared before evaluation.
- **Contract_Condition** — one testable postcondition (`observable_source`, decidable `predicate`,
  `observation_window_ms` default 5000, `required`).
- **Execution** — one run being evaluated.
- **Execution_Claim** — what the Execution reports about itself. Self-reported; never proof.
- **Observation** — an independently recorded fact captured by HauntGraph, not reported by the
  Execution. Carries a non-empty `source`, `capture_ts`, `ingestion_seq`/`ingestion_ts`, one
  `observation_type`, `timestamp_trusted`, `status`.
- **ToolInvocation** — one tool attempt (outcome ∈ committed | failed | rolled_back).
- **Verification_Finding** — links a verdict/per-condition result to supporting Observations and
  Contract_Conditions, or records an evidence gap / checker error / conflict.
- **RunManifest** — insert-only record of a run's identity (task_identity, contract_id/version,
  logical_input_digest, fault_config_digest, fault_seed, report_db_identity).
- **Fix** / **Retest** / **Implementation_Version** — source change / equivalent re-execution /
  recorded source-version id.

## Verdict and alignment vocabularies (closed sets)

- **Outcome_Verdict** ∈ {VERIFIED, VIOLATION, PENDING, INCONCLUSIVE} — judged from Observations only.
- **Claim_Alignment** ∈ {MATCH, OVERCLAIM, UNDERCLAIM, NOT_ASSESSABLE} — judged after the verdict.
  - success + VERIFIED → MATCH; failure + VIOLATION → MATCH
  - success + VIOLATION → **OVERCLAIM** (the Phantom_Success alignment)
  - failure + VERIFIED → UNDERCLAIM
  - PENDING/INCONCLUSIVE, or missing/unrecognized/non-terminal/conflicting claim → NOT_ASSESSABLE
- **observation_type** ∈ {positive, provisional_negative, authoritative_negative, checker_error}.
- **EvidenceClassification** ∈ {Recorded_Fact, Deterministic_Finding, Hypothesis, Unknown}.

## Aggregation precedence

VIOLATION > INCONCLUSIVE > PENDING > VERIFIED. A satisfied condition with an open window still
yields VERIFIED.

## Other terms

**Reported_State**, **Verified_Outcome**, **Observation_Window** (default 5s), **Virtual_Clock**,
**Capture_Timestamp**, **Ingestion_Timestamp**, **Phantom_Success**, **Verification_Passport**
(optional), **Time_Warp** (optional).
