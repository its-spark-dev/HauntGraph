---
inclusion: always
---

# Evidence Integrity — The Non-Negotiable Invariants

These rules protect the product thesis. A change that violates any of them is wrong even if
tests pass. Treat them as load-bearing when writing the engine, store, Fault Lab, API, and UI.

## 1. Absence of evidence is NOT evidence of failure

A missing or not-yet-arrived Observation never produces a VIOLATION.

- Window open, no satisfying/contradicting Observation yet → **PENDING** (per-condition).
- Window expired, still no decisive Observation → **INCONCLUSIVE** (never VIOLATION).
- VIOLATION requires a **trustworthy independent Observation** OR a **verified-negative result
  from an authoritative checker valid for the declared window**. Failure to *observe* the
  expected record is never a verified-negative. (R2, R3, R6 criterion 17.)

## 2. A claim never authors an Observation

- The Execution's self-reported status (success message, tool response, HTTP 200) is an
  **Execution_Claim**, never an Observation, and never alone satisfies a Contract_Condition.
- **Never reclassify a self-reported Execution_Claim as an independent Observation** (R5-5).
- An Observation's `source` is set by the **independent checker itself** (server-controlled),
  never by the agent/claim side. A self-declared source string from the claim side is never
  sufficient to authorize or label an independent Observation. (Enforced in Tasks 5.1, 9.3;
  asserted by `test_claim_cannot_author_independent_observation`.)

## 3. Verdict is independent of claim

- Compute the **Outcome_Verdict from Observations only**; the reported status is never an input.
- Compute **Claim_Alignment only after** the verdict, by comparing reported status to the verdict.
- Changing or removing claim evidence must never change the Outcome_Verdict
  (`test_verdict_independent_of_claim`).

## 4. Verdict finality: append-only history + current selection

- Each evaluation **appends** one immutable `outcome_verdict` row (and derived `claim_alignment`
  row), stamped with logical `evaluation_time` and `seq_cutoff`. There is **no update/delete path**.
- A prior row must be **byte-for-byte unchanged** after a new evaluation.
- Current verdict = greatest logical `evaluation_time`, tie-broken by greatest `seq_cutoff`, then
  greatest row ULID. APIs return `{current, history}`.

## 5. Provenance is mandatory and never fabricated

- Every Verification_Finding references the stable ids of the Observations and Contract_Conditions
  it used; each id resolves to a stored item.
- An evidence-gap Finding references the unmet Contract_Condition and **zero** Observations —
  never invent an Observation id to fill a gap (R5-2).
- Every evidence item carries exactly one `EvidenceClassification` ∈ {Recorded_Fact,
  Deterministic_Finding, Hypothesis, Unknown}. Never render Hypothesis/Unknown as Recorded_Fact.
- Superseded/absent Observations are **retained** (status flag), never deleted; references to them
  are kept and marked superseded/absent.
- An imported Observation with no `capture_ts` is **rejected** with a recorded Finding; it is never
  stored as a Recorded_Fact.

## 6. No fabrication of claims

- Never synthesize an Execution_Claim to produce a MATCH/OVERCLAIM/UNDERCLAIM. Missing,
  unrecognized, non-terminal, or conflicting terminal claims → **NOT_ASSESSABLE**; conflicting
  terminal claims are recorded as a Verification_Finding (R4).

## 7. Integrity of the Kiro-assisted repair evidence (Task 17.2)

Any Kiro-assisted repair demonstration must come from **real** development actions and tests —
a recorded before-VIOLATION, an actual corrected implementation, an after-VERIFIED retest. Never
fabricate or retroactively invent a repair episode or a hook-execution log.
