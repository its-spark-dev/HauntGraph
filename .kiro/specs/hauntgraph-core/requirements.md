# Requirements Document

## Introduction

HauntGraph is an evidence-driven developer tool that investigates the gap between a *Reported Success* (what an AI agent, tool-calling system, or automated workflow claims happened) and a *Verified Outcome* (what can be independently observed and checked against a declared contract). AI agents and automated workflows frequently report successful completion even when the expected external result is missing, invalid, incomplete, or inconsistent — a failure mode this product calls **Phantom Success**.

HauntGraph lets an engineer declare explicit, testable success conditions, inspect the actual execution evidence, detect contradictions between claim and observed state, investigate failures through a polished interactive interface, and demonstrate — through a genuine fix and controlled retest — whether a problem was actually resolved.

The product is built for the Kiroween 2026 Hackathon (deadline December 4, 2026) in the Costume Contest category, using Kiro's spec-driven development workflow. The core demonstration must function without paid LLM API access and must be reproducible from a clean clone. This document specifies the launch-critical capabilities and clearly separates them from optional enhancements.

The guiding principle throughout: **passing an explicit, declared check is evidence that the declared postcondition held — it is not a claim of arbitrary semantic correctness.** Every verdict HauntGraph renders must be traceable to recorded evidence, and no synthetic fixture may be presented as a real-world production observation. A further principle governs this revision: **absence of evidence is not evidence of failure.** HauntGraph distinguishes an independently verified contradiction (a VIOLATION) from an undecided state caused by missing or conflicting evidence (PENDING or INCONCLUSIVE), and it keeps the independently verified outcome strictly separate from the question of whether the execution's self-reported status matched that outcome.

This revision incorporates a product-owner review. Confirmed initial product decisions are now stated as constraints (see the Confirmed Product Constraints section and the individual requirements). Detailed architecture remains deferred to the design phase.

## Confirmed Product Constraints

These product-owner decisions are confirmed for the initial release and are treated as binding constraints by the requirements below. Detailed architecture is deferred to the design phase.

- **Persistent-state demonstration store**: SQLite is used for isolated persistent-state demonstrations.
- **Default Observation_Window**: FIVE SECONDS, configurable per Contract_Condition and testable with a Virtual_Clock.
- **Verifier quantity**: ONE trustworthy independent verifier per required Contract_Condition is sufficient for the MVP, subject to the explicit validity and consistency requirements in R2 and R3.
- **Privacy model**: ALLOWLISTED evidence fields first; pattern-based secret redaction only as defense-in-depth (R10).
- **MCP mode**: STRICTLY read-only tools for the initial release. No write-capable MCP tools ship (R9).
- **Frontend**: React, TypeScript, and React Flow for the Investigation_Interface (R6).
- **Backend**: Python, FastAPI, Pydantic, and SQLite (R1–R5, R8).
- **Developer access**: a small Python command-line interface (R8).

## Glossary

- **HauntGraph**: The overall system comprising the verification engine, evidence store, fault lab, investigation interface, developer CLI, and MCP server.
- **Verification_Engine**: The subsystem that evaluates an Execution against an Outcome_Contract using recorded Observations and produces an Outcome_Verdict and a Claim_Alignment.
- **Evidence_Store**: The subsystem that persists Observations, Execution_Claims, Contract_Conditions, and Verification_Findings with stable identifiers and timestamps.
- **Fault_Lab**: The subsystem that executes isolated, deterministic demonstration scenarios, including controlled fault injection.
- **Scenario_Runner**: The component within the Fault_Lab that executes a declared Scenario repeatably and records its Execution_Claims and Observations.
- **Investigation_Interface**: The interactive web interface used to inspect claims, outcomes, evidence, graphs, findings, and timelines.
- **Spectral_View**: A mode of the Investigation_Interface that visually reveals evidence-backed claim/outcome mismatches (OVERCLAIM or UNDERCLAIM) between Reported_State and Verified_Outcome that are otherwise hidden in a normal view.
- **Developer_CLI**: A Python command-line interface that lets a developer evaluate a supported sample Execution against a contract without using the Investigation_Interface.
- **MCP_Server**: A strictly read-only Model Context Protocol server that lets Kiro retrieve actual HauntGraph evidence and verdicts.
- **Outcome_Contract**: A named, versioned definition of explicit, objectively measurable success conditions declared before an Execution is evaluated.
- **Contract_Condition**: A single testable postcondition within an Outcome_Contract (for example, expected persistent state, artifact existence, or structured-data validity).
- **Execution**: A single run of a workflow or agent-style task that is evaluated by HauntGraph.
- **Execution_Claim**: What an Execution reports about its own result (for example, a success message, tool response, or HTTP status code). A claim is self-reported and is never treated as proof. A claim is assessed at the execution level, not inferred per Contract_Condition.
- **Observation**: An independently recorded fact about actual state or an event, captured by HauntGraph rather than reported by the Execution under test.
- **Verified_Outcome**: The conclusion HauntGraph reaches about an Execution by evaluating Observations against Contract_Conditions; summarized by the Outcome_Verdict.
- **Reported_State**: The state described by an Execution_Claim.
- **Outcome_Verdict**: The classification of an Execution's independently Verified_Outcome, judged only from Observations evaluated against Contract_Conditions. One of VERIFIED, VIOLATION, PENDING, or INCONCLUSIVE. (This is the concept previously called "Verdict"; the four values are unchanged.)
- **VERIFIED**: Outcome_Verdict meaning all required Contract_Conditions are satisfied by sufficient valid evidence.
- **VIOLATION**: Outcome_Verdict meaning a required Contract_Condition is contradicted by a trustworthy independent Observation or a verified-negative result from an authoritative checker valid for the declared window.
- **PENDING**: Outcome_Verdict meaning the Verification_Engine is awaiting a result within an open Observation_Window.
- **INCONCLUSIVE**: Outcome_Verdict meaning the Observation_Window has expired or evidence is in conflict, and the available evidence does not support a definitive conclusion.
- **Claim_Alignment**: The classification of the relationship between an Execution's reported status and its Outcome_Verdict. One of MATCH, OVERCLAIM, UNDERCLAIM, or NOT_ASSESSABLE. Claim_Alignment is independent of the Outcome_Verdict and is never used to determine the Outcome_Verdict.
- **MATCH**: Claim_Alignment meaning the Execution's reported status agrees with the Outcome_Verdict (reported success with VERIFIED, or reported failure with VIOLATION).
- **OVERCLAIM**: Claim_Alignment meaning the Execution reported success but the Outcome_Verdict is VIOLATION. This is the Phantom_Success alignment.
- **UNDERCLAIM**: Claim_Alignment meaning the Execution reported failure but the Outcome_Verdict is VERIFIED.
- **NOT_ASSESSABLE**: Claim_Alignment meaning the Outcome_Verdict is PENDING or INCONCLUSIVE, so alignment cannot yet be judged.
- **Observation_Window**: A declared, bounded time interval during which an Observation that satisfies a Contract_Condition may still arrive before a deadline expires. The default length is five seconds, configurable per Contract_Condition.
- **Virtual_Clock**: A controllable, injectable time source used by the Fault_Lab and the Verification_Engine so that Observation_Window timing is deterministic and testable without real elapsed time.
- **Verification_Finding**: A recorded statement produced by the Verification_Engine that links an Outcome_Verdict (or a per-condition result) to the specific Observations and Contract_Conditions supporting it, or that records an evidence gap, a checker error, or a conflict.
- **Evidence_Classification**: The category assigned to an item of evidence — one of Recorded_Fact, Deterministic_Finding, Hypothesis, or Unknown.
- **Recorded_Fact**: Evidence that is a directly observed and stored Observation.
- **Deterministic_Finding**: Evidence derived by a defined, repeatable rule from Recorded_Facts.
- **Hypothesis**: A tentative explanation that is explicitly marked as not independently confirmed.
- **Unknown**: An explicitly recorded gap where required evidence is absent.
- **Capture_Timestamp**: The time at which an Observation's underlying fact or event occurred or was captured at its source.
- **Ingestion_Timestamp**: The time at which the Evidence_Store recorded the Observation.
- **Phantom_Success**: The failure mode, and the flagship demonstration Scenario, in which a success Execution_Claim is contradicted by a valid outcome-verification result — that is, reported success together with an Outcome_Verdict of VIOLATION, which HauntGraph classifies as an OVERCLAIM.
- **Fix**: An actual change to source code or configuration, identified by a recorded change reference (for example a Git commit SHA or diff hash), intended to resolve a VIOLATION.
- **Retest**: A re-execution of an equivalent Scenario using the same task definition, the same Outcome_Contract version and verification semantics, the same logical inputs, and the same fault-injection configuration, after a Fix, used to compare before and after.
- **Implementation_Version**: A recorded identifier for the source-code or configuration version used by an Execution. The Implementation_Version is allowed to differ between a before Execution and an after Execution in a Fix and Retest comparison.
- **Verification_Passport**: An optional exportable summary record of an Execution's contract, evidence, Outcome_Verdict, and Claim_Alignment.
- **Time_Warp**: An optional time-based investigation view that replays recorded events along a timeline.

## Requirements

### Requirement 1: Outcome Contracts

**User Story:** As an engineer developing AI agents, I want to declare explicit, testable success conditions before an execution is evaluated, so that verification is judged against conditions I defined rather than against the agent's own report.

#### Acceptance Criteria

1. THE HauntGraph SHALL represent an Outcome_Contract as a record containing a name of 1 to 128 characters, a version identifier, and 1 to 100 Contract_Conditions.
2. THE HauntGraph SHALL support Contract_Conditions that express expected persistent state, artifact existence, and structured-data validity.
3. WHEN a developer submits an Outcome_Contract definition, THE Verification_Engine SHALL validate that each Contract_Condition specifies a postcondition that names an observable source and a decidable predicate yielding a true or false result, before the contract is stored.
4. IF a submitted Outcome_Contract definition contains zero Contract_Conditions, THEN THE Verification_Engine SHALL reject the definition, leave the Evidence_Store unchanged, and return a message indicating that at least one Contract_Condition is required.
5. IF an Outcome_Contract definition contains a Contract_Condition whose predicate cannot be resolved to a true or false result against a named observable source, THEN THE Verification_Engine SHALL reject the definition, leave the Evidence_Store unchanged, and return a message identifying the non-measurable Contract_Condition.
6. THE Evidence_Store SHALL store Outcome_Contract definitions separately from Observations and Execution_Claims.
7. WHEN the Verification_Engine evaluates an Execution, THE Verification_Engine SHALL reference exactly one Outcome_Contract version that was in effect for that Execution.
8. IF two or more stored Outcome_Contract versions share the same name and no single version is identified for an Execution, THEN THE Verification_Engine SHALL reject the evaluation and return a message indicating that the Execution must bind to exactly one Outcome_Contract version.
9. IF an Execution is evaluated against a Contract_Condition that references an observable source absent from the current environment, THEN THE Verification_Engine SHALL record that Contract_Condition as Unknown rather than as satisfied.
10. IF an Execution is evaluated against a Contract_Condition that references state the HauntGraph cannot observe, THEN THE Verification_Engine SHALL record that Contract_Condition as Unknown rather than as satisfied.
11. WHERE an Outcome_Contract uses a persistent-state Contract_Condition for the isolated demonstration, THE HauntGraph SHALL evaluate that Contract_Condition against a local SQLite store.

**Edge cases and failure scenarios**
- An empty Outcome_Contract (zero Contract_Conditions) is submitted.
- A Contract_Condition uses a vague predicate (for example, "report looks correct") with no measurable test.
- Two Outcome_Contract versions share a name; the Execution must bind to exactly one version.
- A Contract_Condition references an observation source that does not exist in the current environment.

**Evidence needed to prove implementation**
- Stored Outcome_Contract records showing name, version, and separated Contract_Conditions.
- An automated test demonstrating rejection of a non-measurable Contract_Condition (criterion 5).
- An automated test demonstrating rejection of an empty Outcome_Contract (criterion 4).
- An automated test showing an Execution binds to a specific contract version (criterion 7).
- An automated test showing rejection when a name maps to multiple versions without a single binding (criterion 8).
- A stored record showing a Contract_Condition classified as Unknown for an absent observation source or unobservable state (criteria 9 and 10).

### Requirement 2: Independent Outcome Verification

**User Story:** As an engineer, I want HauntGraph to independently verify what actually happened rather than trusting the agent's success message, so that a false success claim cannot pass as a real outcome and a missing observation is never mistaken for a confirmed failure.

#### Acceptance Criteria

1. WHEN the Verification_Engine evaluates an Execution, THE Verification_Engine SHALL classify each item of input evidence as exactly one of Execution_Claim or Observation and SHALL record that classification for every item before determining an Outcome_Verdict.
2. THE Verification_Engine SHALL determine an Outcome_Verdict using only evidence classified as Observation evaluated against Contract_Conditions, and SHALL exclude all Execution_Claim evidence from the Outcome_Verdict determination.
3. WHEN an Execution_Claim reports success, THE Verification_Engine SHALL assign a VERIFIED Outcome_Verdict only if every required Contract_Condition is satisfied by at least one Observation whose source attribute identifies it as independently captured by HauntGraph.
4. THE Verification_Engine SHALL classify a success message, a successful tool response, and an HTTP status code as Execution_Claim evidence, and SHALL NOT treat any of these three alone as satisfying a Contract_Condition.
5. IF an Execution_Claim reports success AND a trustworthy independent Observation, or a verified-negative result from an authoritative checker valid for the declared Observation_Window, contradicts a required Contract_Condition, THEN THE Verification_Engine SHALL assign a VIOLATION Outcome_Verdict.
6. WHEN the Evidence_Store records an Observation, THE Evidence_Store SHALL store a source attribute identifying the Observation as independently captured by HauntGraph and a type attribute distinguishing it from an Execution_Claim.
7. IF the only evidence available for an Execution is an Execution_Claim AND the Observation_Window for a required Contract_Condition remains open, THEN THE Verification_Engine SHALL assign PENDING for that Contract_Condition and SHALL NOT assign VIOLATION on the basis of the absent Observation.
8. IF the only evidence available for an Execution is an Execution_Claim AND the Observation_Window for a required Contract_Condition has expired with no independent Observation, THEN THE Verification_Engine SHALL assign INCONCLUSIVE for that Contract_Condition and SHALL NOT assign VIOLATION or VERIFIED on the basis of the absent Observation.
9. THE Verification_Engine SHALL assign a VIOLATION to a required Contract_Condition only when a trustworthy independent Observation, or a verified-negative result from an authoritative checker valid for the declared Observation_Window, contradicts that Contract_Condition.
10. THE Verification_Engine SHALL NOT assign a VERIFIED Outcome_Verdict on the basis of a success Execution_Claim alone.
11. WHERE a required Contract_Condition has exactly one trustworthy independent verifier, THE Verification_Engine SHALL treat that single verifier's valid result as sufficient to satisfy or contradict that Contract_Condition for the MVP.

**Edge cases and failure scenarios**
- The Execution reports HTTP 200 but an independent check finds no persistent record within the open window (PENDING until expiry; INCONCLUSIVE at expiry if still absent; VIOLATION only if an authoritative check confirms the record is absent as a verified-negative within the window).
- The Execution reports failure but the persistent outcome actually exists (claim pessimistic, outcome present → Outcome_Verdict VERIFIED, Claim_Alignment UNDERCLAIM).
- A tool response is well-formed but describes an action that did not take effect, and an independent Observation confirms the persistent outcome is absent (VIOLATION).
- The only available evidence is the Execution_Claim itself (no independent Observation): PENDING while the window is open, INCONCLUSIVE after expiry — never VIOLATION or VERIFIED.

**Evidence needed to prove implementation**
- An automated test where a success Execution_Claim with no supporting Observation does not produce VERIFIED (criteria 3 and 10).
- An automated test of the Phantom_Success case producing VIOLATION on an independent verified-negative Observation (criteria 5 and 9).
- Stored evidence records showing Execution_Claim and Observation stored as distinct, labeled types (criteria 1 and 6).
- An automated test where the only evidence is an Execution_Claim and the resulting Outcome_Verdict is PENDING while the window is open and INCONCLUSIVE after expiry, never VIOLATION (criteria 7 and 8).

### Requirement 3: Explicit Outcome Verdict Semantics

**User Story:** As an engineer, I want precisely defined outcome-verdict rules for ambiguous situations, so that I can trust what each verdict means and never mistake an unverified outcome for a confirmed failure.

#### Acceptance Criteria

1. WHEN the Verification_Engine completes evaluation of an Execution, THE Verification_Engine SHALL assign exactly one Outcome_Verdict from the set {VERIFIED, VIOLATION, PENDING, INCONCLUSIVE} to that Execution.
2. WHEN every required Contract_Condition for an Execution is satisfied by at least one valid Observation and no required Contract_Condition is Unknown, VIOLATION, INCONCLUSIVE, or awaiting evidence, THE Verification_Engine SHALL assign VERIFIED, regardless of whether any satisfied Contract_Condition's Observation_Window remains open.
3. IF at least one required Contract_Condition is Unknown while all other required Contract_Conditions are satisfied by valid Observations, THEN THE Verification_Engine SHALL NOT assign VERIFIED and SHALL assign PENDING while the Observation_Window for the Unknown Contract_Condition remains open or INCONCLUSIVE after that Observation_Window has expired.
4. WHEN at least one required Contract_Condition is contradicted by a trustworthy independent Observation or a verified-negative authoritative-checker result valid for the declared Observation_Window, THE Verification_Engine SHALL assign VIOLATION as the overall Outcome_Verdict.
5. WHEN a required Contract_Condition is satisfied by a valid Observation whose Capture_Timestamp is at or before the Observation_Window expiry, THE Verification_Engine SHALL treat that Contract_Condition as SATISFIED and SHALL NOT treat that Contract_Condition as PENDING, even while that Contract_Condition's Observation_Window remains open.
6. THE Verification_Engine SHALL assign a per-condition result of PENDING to a required Contract_Condition only WHILE that Contract_Condition's Observation_Window remains open AND no valid Observation yet satisfies that Contract_Condition AND no valid Observation yet contradicts that Contract_Condition.
7. WHEN at least one required Contract_Condition has a per-condition result of PENDING AND no required Contract_Condition has a per-condition result of VIOLATION or INCONCLUSIVE, THE Verification_Engine SHALL assign PENDING as the overall Outcome_Verdict.
8. WHEN the Observation_Window for every required Contract_Condition has expired and the available valid Observations neither satisfy nor contradict the required Contract_Conditions, THE Verification_Engine SHALL assign INCONCLUSIVE.
9. IF a required Observation for a Contract_Condition is absent at the moment the Observation_Window for that Contract_Condition expires, THEN THE Verification_Engine SHALL assign INCONCLUSIVE for that Contract_Condition and SHALL NOT assign VIOLATION on the basis of the absent Observation.
10. IF an evidence checker returns an error while evaluating a Contract_Condition, THEN THE Verification_Engine SHALL assign INCONCLUSIVE for that Contract_Condition, SHALL record the checker error as a Verification_Finding, and SHALL preserve any Observations already recorded for that Contract_Condition.
11. IF two trustworthy independent Observations for the same Contract_Condition remain irreconcilably conflicting, THEN THE Verification_Engine SHALL resolve that single Contract_Condition to INCONCLUSIVE before any cross-condition aggregation, SHALL NOT resolve that Contract_Condition to VIOLATION, and SHALL record both conflicting Observations as a Verification_Finding.
12. WHEN the Observation_Window for a Contract_Condition has expired and a satisfying valid Observation was recorded with a Capture_Timestamp at or before the Observation_Window expiry, THE Verification_Engine SHALL treat that Contract_Condition as satisfied.
13. IF a satisfying Observation for a Contract_Condition is recorded with a Capture_Timestamp after the Observation_Window expiry, THEN THE Verification_Engine SHALL NOT treat that Contract_Condition as satisfied on the basis of that Observation.
14. THE Verification_Engine SHALL NOT assign VIOLATION to a Contract_Condition unless a trustworthy independent Observation or a verified-negative authoritative-checker result contradicts that Contract_Condition.
15. WHEN per-condition results for an Execution are mixed, THE Verification_Engine SHALL first resolve each required Contract_Condition to a single per-condition result (including resolving any intra-condition conflict to INCONCLUSIVE per criterion 11), and SHALL then aggregate the per-condition results into exactly one overall Outcome_Verdict using the precedence VIOLATION over INCONCLUSIVE over PENDING over VERIFIED, such that any required Contract_Condition resolved to VIOLATION yields VIOLATION, otherwise any required Contract_Condition resolved to INCONCLUSIVE yields INCONCLUSIVE, otherwise any required Contract_Condition still PENDING within an open Observation_Window yields PENDING, otherwise the Outcome_Verdict is VERIFIED.
16. WHEN every required Contract_Condition is resolved to SATISFIED, THE Verification_Engine SHALL assign VERIFIED even if one or more of those Contract_Conditions' Observation_Windows remain open, because a satisfied Contract_Condition no longer awaits evidence.
17. THE Verification_Engine SHALL use the Virtual_Clock as the time source for every Observation_Window evaluation so that window expiry is deterministic and testable.

**Edge cases and failure scenarios**
- Every required Contract_Condition is satisfied by a valid Observation while one or more of those Contract_Conditions' Observation_Windows remain open; the overall Outcome_Verdict is VERIFIED, not PENDING, because a satisfied Contract_Condition no longer awaits evidence (criteria 5 and 16).
- A satisfying Observation is recorded with a Capture_Timestamp after the Observation_Window expiry; the Contract_Condition is not treated as satisfied on the basis of that Observation (criteria 12 and 13).
- An evidence checker returns an error partway through evaluation; the affected Contract_Condition is assigned INCONCLUSIVE and a Verification_Finding is recorded (criterion 10).
- Two trustworthy Observations disagree about whether a record exists for the same Contract_Condition; that single Contract_Condition is resolved to INCONCLUSIVE before cross-condition aggregation and never to VIOLATION, and both Observations are recorded (criterion 11).
- Every required Contract_Condition is satisfied except one that is Unknown; the overall Outcome_Verdict is not VERIFIED (criteria 2 and 3).
- One required Contract_Condition is irreconcilably conflicting (resolved to INCONCLUSIVE) while a separate, unambiguous required Contract_Condition is a confirmed VIOLATION; the overall Outcome_Verdict is VIOLATION by precedence (criteria 11 and 15).
- One required Contract_Condition is a confirmed VIOLATION while another is INCONCLUSIVE from a checker error; the overall Outcome_Verdict is VIOLATION by precedence (criterion 15).

**Evidence needed to prove implementation**
- The documented Verdict Decision Matrix (per-condition and overall-aggregation tables) in this document, implemented and tested.
- Automated tests covering each of the four Outcome_Verdicts, including the absent-Observation-after-expiry case (criterion 9), the checker-error case (criterion 10), the irreconcilable intra-condition conflict case (criterion 11), the at-or-before-expiry delayed-consistency case (criterion 12), the after-expiry rejection case (criterion 13), and the mixed-state precedence case (criterion 15).
- An automated test asserting that an Execution whose required Contract_Conditions are all satisfied while at least one Observation_Window is still open is assigned VERIFIED and never PENDING (criteria 5 and 16).
- An automated test asserting that one required Contract_Condition resolved to INCONCLUSIVE by an irreconcilable intra-condition conflict, combined with a separate unambiguous required Contract_Condition that is a confirmed VIOLATION, aggregates to an overall Outcome_Verdict of VIOLATION (criteria 11 and 15).
- A stored Verification_Finding recording a checker error (criterion 10) and a stored Verification_Finding recording two conflicting Observations for a single Contract_Condition (criterion 11).
- An automated test driving Observation_Window expiry through the Virtual_Clock (criterion 17).

### Requirement 4: Claim Alignment

**User Story:** As an engineer, I want HauntGraph to report, separately from the verified outcome, whether the execution's self-reported status matched reality, so that I can see a phantom success as an overclaim without that report ever influencing the verified outcome itself.

#### Acceptance Criteria

1. WHEN the Verification_Engine has assigned an Outcome_Verdict to an Execution, THE Verification_Engine SHALL assign exactly one Claim_Alignment from the set {MATCH, OVERCLAIM, UNDERCLAIM, NOT_ASSESSABLE} to that Execution.
2. THE Verification_Engine SHALL assess Claim_Alignment at the execution level using the Execution's reported status, and SHALL NOT infer a per-Contract_Condition claim from an execution-level success or failure message.
3. WHEN an Execution reports success AND the Outcome_Verdict is VERIFIED, THE Verification_Engine SHALL assign MATCH.
4. WHEN an Execution reports failure AND the Outcome_Verdict is VIOLATION, THE Verification_Engine SHALL assign MATCH.
5. WHEN an Execution reports success AND the Outcome_Verdict is VIOLATION, THE Verification_Engine SHALL assign OVERCLAIM and SHALL record the Execution as an instance of Phantom_Success.
6. WHEN an Execution reports failure AND the Outcome_Verdict is VERIFIED, THE Verification_Engine SHALL assign UNDERCLAIM.
7. WHEN the Outcome_Verdict is PENDING or INCONCLUSIVE, THE Verification_Engine SHALL assign NOT_ASSESSABLE and SHALL NOT assign MATCH, OVERCLAIM, or UNDERCLAIM.
8. THE Verification_Engine SHALL compute Claim_Alignment only after the Outcome_Verdict is determined, and SHALL NOT use the Execution's reported status as input to the Outcome_Verdict.
9. IF an Execution records no success or failure claim, THEN THE Verification_Engine SHALL assign NOT_ASSESSABLE regardless of the Outcome_Verdict and SHALL NOT fabricate a claim to produce a MATCH, OVERCLAIM, or UNDERCLAIM.
10. IF an Execution records a reported status that is unrecognized or non-terminal, THEN THE Verification_Engine SHALL assign NOT_ASSESSABLE regardless of the Outcome_Verdict.
11. IF an Execution records conflicting terminal claims, including both a success claim and a failure claim, THEN THE Verification_Engine SHALL assign NOT_ASSESSABLE regardless of the Outcome_Verdict and SHALL record the conflicting claims as a Verification_Finding.
12. THE HauntGraph SHALL NOT fabricate or synthesize an Execution_Claim to fill a missing, unrecognized, non-terminal, or conflicting reported status, and SHALL assign NOT_ASSESSABLE unless the recorded claims support a defensible MATCH, OVERCLAIM, or UNDERCLAIM classification.

**Edge cases and failure scenarios**
- Reported success with Outcome_Verdict VIOLATION (the flagship Phantom_Success → OVERCLAIM, criterion 5).
- Reported failure with Outcome_Verdict VERIFIED (pessimistic claim → UNDERCLAIM, criterion 6).
- Outcome_Verdict PENDING while the window is open (alignment NOT_ASSESSABLE, criterion 7).
- An execution emits only a single success message; no per-condition claim is inferred from it (criterion 2).
- An Execution records no success or failure claim at all; Claim_Alignment is NOT_ASSESSABLE and no claim is fabricated (criteria 9 and 12).
- An Execution records an unrecognized or non-terminal reported status; Claim_Alignment is NOT_ASSESSABLE (criterion 10).
- An Execution records both a terminal success claim and a terminal failure claim; Claim_Alignment is NOT_ASSESSABLE and the conflict is recorded as a Verification_Finding (criterion 11).

**Evidence needed to prove implementation**
- An automated test asserting OVERCLAIM for reported success with Outcome_Verdict VIOLATION and that the Execution is recorded as Phantom_Success (criterion 5).
- An automated test asserting NOT_ASSESSABLE for PENDING and INCONCLUSIVE Outcome_Verdicts (criterion 7).
- An automated test asserting the reported status is never fed into the Outcome_Verdict determination (criterion 8), paired with the R2 tests.
- An automated test asserting NOT_ASSESSABLE for a missing claim, for an unrecognized or non-terminal reported status, and for conflicting terminal claims, with no fabricated claim and with a recorded Verification_Finding for the conflicting-claims case (criteria 9, 10, 11, and 12).
- The Claim_Alignment table in this document, implemented and tested.

### Requirement 5: Evidence Provenance

**User Story:** As an engineer, I want every verification result to reference the exact evidence and conditions behind it, so that I can audit a verdict and trust that no observation or explanation was fabricated.

#### Acceptance Criteria

1. WHEN the Verification_Engine produces an Outcome_Verdict, THE Verification_Engine SHALL produce a Verification_Finding that references the stable identifier of every Observation and every Contract_Condition used to reach that Outcome_Verdict, such that each referenced identifier resolves to an item stored in the Evidence_Store.
2. WHEN the Verification_Engine records an evidence gap for a Contract_Condition, THE Verification_Engine SHALL produce a Verification_Finding that references the stable identifier of the unmet Contract_Condition and references zero Observations, and SHALL NOT invent an Observation identifier to fill the gap.
3. WHEN the Evidence_Store stores an Observation, Execution_Claim, Contract_Condition, or Verification_Finding, THE Evidence_Store SHALL store it as a distinct record type and SHALL assign it a stable identifier that is unique across all stored items and that remains unchanged for the lifetime of the item.
4. WHEN the Evidence_Store stores an Observation, THE Evidence_Store SHALL record a non-empty source attribute identifying the origin of the Observation, a Capture_Timestamp indicating when the underlying fact or event occurred or was captured, and an Ingestion_Timestamp indicating when the Evidence_Store recorded the Observation.
5. THE HauntGraph SHALL NOT reclassify a self-reported Execution_Claim as an independent Observation.
6. WHEN the HauntGraph stores an item of evidence, THE HauntGraph SHALL assign it exactly one Evidence_Classification from the set {Recorded_Fact, Deterministic_Finding, Hypothesis, Unknown}.
7. WHEN the HauntGraph presents a causal explanation that is not derived by a defined rule from one or more Recorded_Facts, THE HauntGraph SHALL label the explanation as a Hypothesis.
8. THE HauntGraph SHALL NOT present an item classified as Hypothesis or Unknown as a Recorded_Fact.
9. IF required evidence for a Contract_Condition is absent, THEN THE HauntGraph SHALL record the gap as an Unknown that references the stable identifier of the unmet Contract_Condition.
10. THE HauntGraph SHALL NOT create an Observation that lacks a recorded source attribute captured from an actual source.
11. IF a Verification_Finding references an Observation that has been deleted or superseded, THEN THE HauntGraph SHALL retain the referenced identifier and indicate the referenced Observation as superseded or absent rather than removing the reference.
12. IF an imported Observation has no Capture_Timestamp, THEN THE Evidence_Store SHALL reject the Observation and record a Verification_Finding indicating the missing timestamp, and SHALL NOT store the Observation as a Recorded_Fact.

**Edge cases and failure scenarios**
- A Verification_Finding references an Observation that was later deleted or superseded (the reference identifier is retained and the Observation is indicated as superseded or absent — criterion 11).
- Two Observations share the same source but different Capture_Timestamps (each retains its own stable identifier and distinct timestamps — criteria 3 and 4).
- An explanation of *why* a failure occurred is plausible but unconfirmed (must be labeled a Hypothesis — criterion 7).
- A Capture_Timestamp is missing from an imported Observation (the Observation is rejected and not stored as a Recorded_Fact — criterion 12).
- A Verification_Finding records an evidence gap and legitimately references zero Observations (criterion 2).

**Evidence needed to prove implementation**
- Stored Verification_Findings showing references to the Observation and Contract_Condition identifiers they rely on, with each identifier resolving to a stored item, and an evidence-gap Finding that references zero Observations and the unmet Contract_Condition (criteria 1 and 2).
- An automated test asserting every evidence item carries a stable, unique identifier that remains unchanged, that records are stored as distinct types, and that every Observation carries a non-empty source, a Capture_Timestamp, and an Ingestion_Timestamp (criteria 3 and 4).
- An automated test asserting an Execution_Claim is never reclassified as an Observation (criterion 5).
- An automated test asserting exactly one Evidence_Classification is assigned per evidence item and that an item classified as Hypothesis or Unknown is never rendered as a Recorded_Fact (criteria 6 and 8).
- An automated test asserting that an absent Capture_Timestamp on an imported Observation causes rejection and a recorded Verification_Finding, and that a retained reference to a deleted or superseded Observation is indicated as superseded or absent (criteria 11 and 12).

### Requirement 6: Controlled Fault Lab

**User Story:** As an engineer, I want a genuinely executable, isolated scenario that produces a false success claim on demand from real executed code, so that I can reproduce and investigate the Phantom Success problem reliably.

#### Acceptance Criteria

1. THE Fault_Lab SHALL provide an executable Scenario named Phantom_Success that drives a local SQLite-backed report-persistence workflow with a controlled transient persistence fault in which the first write attempt fails.
2. WHEN the Phantom_Success Scenario runs with its buggy implementation, THE Scenario_Runner SHALL produce an Execution_Claim with a status of success WHILE the expected persistent outcome declared by the Scenario remains unestablished, such that the Execution is classified as OVERCLAIM with an Outcome_Verdict of VIOLATION.
3. WHEN the Phantom_Success Scenario runs with its corrected implementation, THE Scenario_Runner SHALL handle the transient fault, retry within a bounded retry policy, independently verify persistence, and produce a success Execution_Claim only when every declared Contract_Condition is satisfied.
4. WHEN a Scenario is executed, THE Scenario_Runner SHALL run it within an isolated demonstration environment that performs no read or write operations against any production system, external network endpoint, or shared persistent store outside the demonstration environment.
5. WHEN the same Scenario is executed two or more times with an identical configuration and no change to the enabled fault injection between runs, THE Scenario_Runner SHALL produce an identical Execution_Claim status and an identical set of Contract_Condition results across all runs.
6. WHEN a Scenario run completes, THE Scenario_Runner SHALL record the resulting Execution_Claim and every Observation produced during that run into the Evidence_Store before the run is reported as finished.
7. THE Scenario_Runner SHALL derive every recorded Execution_Claim and Observation from the actual executed Scenario code, and SHALL NOT present prewritten static JSON as the result of a Scenario run.
8. WHERE controlled fault injection is enabled for a Scenario, THE Scenario_Runner SHALL inject the declared fault on every run such that repeated runs with the same configuration produce identical fault effects.
9. WHEN Scenario-produced data is written to the Evidence_Store, THE HauntGraph SHALL tag each such record with a fixture indicator distinguishing it from real-world production Observations.
10. WHERE controlled fault injection is disabled for a Scenario, THE Scenario_Runner SHALL produce an Execution_Claim reflecting the Scenario's non-faulty outcome with no injected fault effects present.
11. IF the Phantom_Success fault remains unresolved for a run, THEN THE Scenario_Runner SHALL permit a truthful failure report and SHALL NOT label that run VERIFIED.
12. IF a Scenario run cannot complete within its isolated demonstration environment, THEN THE Scenario_Runner SHALL record the run as failed in the Evidence_Store, SHALL surface a failure indication identifying the run as not completed, and SHALL NOT emit a VERIFIED Outcome_Verdict for that run.
13. IF an Observation that records the expected persistent record as absent is captured BEFORE the Observation_Window deadline for a flagship Contract_Condition AND no trusted terminal contradiction has been established, THEN THE Verification_Engine SHALL treat that absent-record Observation as PROVISIONAL and SHALL NOT assign VIOLATION on the basis of that provisional absent-record Observation alone.
14. WHEN a successful independent persistence check for a flagship Contract_Condition records a satisfying Observation with a Capture_Timestamp at or before the Observation_Window deadline, THE Verification_Engine SHALL treat that Contract_Condition as SATISFIED under delayed-consistency-within-the-window semantics, even when an earlier provisional absent-record Observation was recorded for that Contract_Condition.
15. WHEN an authoritative negative check for a flagship Contract_Condition returns a verified-negative result at the Observation_Window deadline, OR a trusted terminal or irreversible contradiction is established for that Contract_Condition at any time within the window, THE Verification_Engine SHALL assign VIOLATION for that Contract_Condition.
16. IF the outcome of a flagship Contract_Condition cannot be authoritatively determined after the Observation_Window deadline expires, THEN THE Verification_Engine SHALL assign INCONCLUSIVE for that Contract_Condition and SHALL NOT assign VIOLATION or VERIFIED.
17. THE Verification_Engine SHALL NOT equate a failure to OBSERVE the expected persistent record with a verified-negative result, and SHALL require an authoritative negative check or a trusted terminal contradiction to establish a verified-negative result.
18. WHEN the Evidence_Store records a flagship Observation, THE Evidence_Store SHALL record a Capture_Timestamp indicating when the underlying persistence fact was captured at its source and an Ingestion_Timestamp indicating when the Evidence_Store recorded the Observation, and THE Verification_Engine SHALL evaluate Observation_Window timing using the Capture_Timestamp rather than the Ingestion_Timestamp.
19. IF a satisfying flagship Observation is recorded with a Capture_Timestamp after the Observation_Window deadline, THEN THE Verification_Engine SHALL NOT count that late Observation as satisfying the flagship Contract_Condition.
20. IF a flagship Observation carries a timestamp that cannot be trusted, THEN THE Verification_Engine SHALL NOT use that Observation to satisfy or contradict a Contract_Condition and THE Evidence_Store SHALL record the untrusted-timestamp condition as a Verification_Finding.

**Edge cases and failure scenarios**
- The isolated environment is unavailable at run time (criterion 12).
- A Scenario is run twice and must yield identical claims and condition results (criterion 5).
- Fault injection is toggled off, and the Scenario should then produce a non-faulty outcome (criterion 10).
- Scenario data is mistakenly treated as production data (must be prevented by criterion 9).
- A reviewer suspects the demo is canned; results must be shown to come from executed code, not static JSON (criterion 7).
- An early read finds the expected record absent, but a bounded retry persists the record before the deadline; the Contract_Condition is SATISFIED, not VIOLATION, because the early absent-record Observation was provisional (criteria 13 and 14).
- An authoritative negative check confirms the record is absent at the deadline, or a trusted terminal contradiction is established; VIOLATION is assigned (criterion 15).
- The persistence checker is unavailable or errors and the outcome cannot be authoritatively determined after expiry; the result is INCONCLUSIVE, never VIOLATION (criterion 16).
- A satisfying Observation arrives with a Capture_Timestamp after the deadline; it does not count as satisfying the flagship Contract_Condition (criterion 19).
- An Observation carries an untrusted timestamp; it is not used to satisfy or contradict and is recorded as such (criterion 20).

**Evidence needed to prove implementation**
- A runnable Phantom_Success Scenario with buggy and corrected implementations and their recorded Execution_Claims and Observations (criteria 1, 2, and 3).
- An automated test asserting repeated runs yield identical claims and condition results (criterion 5).
- An automated test asserting recorded results originate from executed Scenario code rather than static JSON (criterion 7).
- Stored data showing fixture labeling (criterion 9).
- An automated test asserting isolation (no production, external network, or shared persistent store dependency) in the Scenario environment (criterion 4).
- An automated test asserting an early negative followed by a successful retry or persistence within the window resolves the Contract_Condition to SATISFIED rather than VIOLATION (criteria 13 and 14).
- An automated test asserting a definitive authoritative negative check at the deadline resolves the Contract_Condition to VIOLATION (criterion 15).
- An automated test asserting an unavailable or erroring persistence checker resolves the Contract_Condition to INCONCLUSIVE rather than VIOLATION (criterion 16).
- An automated test asserting a late-Capture_Timestamp satisfying Observation is not counted and an untrusted-timestamp Observation is excluded and recorded as a Verification_Finding (criteria 19 and 20).

### Requirement 7: Haunted Investigation Interface

**User Story:** As an engineer and as a newcomer evaluating the tool, I want a polished interactive interface that makes the verification problem understandable, so that I can see what was reported, what was observed, and where the claim and the outcome disagree.

#### Acceptance Criteria

1. WHEN a user selects an Execution, THE Investigation_Interface SHALL display the Reported_State and the Verified_Outcome for that Execution in two clearly separated panels, each labeled with its source.
2. WHEN a user selects an Execution, THE Investigation_Interface SHALL render an execution and evidence graph in which each Execution, Execution_Claim, Observation, and Verification_Finding appears as a distinct node and each reference between them appears as a labeled edge, such that every node and every edge maps to a record stored in the Evidence_Store.
3. WHILE the Spectral_View is active for a selected Execution whose Claim_Alignment is OVERCLAIM or UNDERCLAIM, THE Investigation_Interface SHALL display an evidence-backed mismatch highlight that reveals the actual evidence relationships backing the Claim_Alignment, including the inspectable supporting Contract_Conditions and Observations and the nodes, edges, and Verification_Findings that back that state, labeling the highlighted mismatch as OVERCLAIM or UNDERCLAIM accordingly.
4. WHILE the Spectral_View is active for a selected Execution whose Claim_Alignment is MATCH, THE Investigation_Interface SHALL display an explicit "no verified claim/outcome mismatch" indication and SHALL NOT highlight any item as a contradiction.
5. WHILE the Spectral_View is active for a selected Execution whose Claim_Alignment is NOT_ASSESSABLE, THE Investigation_Interface SHALL display an explicit "insufficient or pending verification" indication that is distinct from the MATCH "no verified mismatch" indication and distinct from any OVERCLAIM or UNDERCLAIM mismatch highlight, and SHALL NOT present the NOT_ASSESSABLE state as a confirmed match and SHALL NOT present it as a contradiction.
6. THE Investigation_Interface SHALL derive every Spectral_View presentation from the stored Outcome_Verdict and Claim_Alignment and from the stored evidence relationships, and SHALL NOT convey the Spectral_View state by a color or label change alone without revealing the backing nodes, edges, and Verification_Findings.
7. WHEN a user selects a Verification_Finding, THE Investigation_Interface SHALL display the Observations and Contract_Conditions referenced by that Verification_Finding.
8. THE Investigation_Interface SHALL present a time-ordered investigation view driven by stored events in which each Observation and recorded event is positioned by its recorded Capture_Timestamp in ascending order.
9. THE Investigation_Interface SHALL display the Evidence_Classification label of each evidence item it displays, adjacent to that item.
10. WHERE a Halloween visual element is displayed, THE Investigation_Interface SHALL bind that element to a specific verification state, Outcome_Verdict, or Claim_Alignment such that the element's appearance changes with that state, rather than remaining static decoration.
11. IF no Observation, Execution_Claim, or Verification_Finding exists for a selected Execution, THEN THE Investigation_Interface SHALL display an explicit empty-state message and SHALL NOT display an inferred Verified_Outcome.
12. WHILE a selected Execution has a PENDING Outcome_Verdict with an open Observation_Window, THE Investigation_Interface SHALL display the PENDING state and SHALL NOT display a failed or passed outcome.
13. THE Investigation_Interface SHALL provide accessible text labels for each interactive element and SHALL support keyboard navigation to select Executions, Verification_Findings, and graph nodes.
14. WHERE the user agent indicates a reduced-motion preference, THE Investigation_Interface SHALL disable or reduce non-essential animation while preserving the verification information conveyed by each visual element.

**Edge cases and failure scenarios**
- An Execution has a PENDING Outcome_Verdict with an open Observation_Window (the interface must show pending, not failed).
- The evidence graph contains many nodes and must remain legible and keyboard-navigable.
- A newcomer with no context opens the interface and must be able to identify the overclaim contradiction.
- The Spectral_View is toggled with a MATCH alignment present; it must show an explicit "no verified mismatch" indication and no false contradiction (criterion 4).
- The Spectral_View is toggled with a NOT_ASSESSABLE alignment (PENDING or INCONCLUSIVE); it must show an explicit "insufficient or pending verification" presentation that is distinct from MATCH and is not a contradiction (criterion 5).
- A user who prefers reduced motion must still receive the full verification meaning (criterion 14).

**Evidence needed to prove implementation**
- The running Investigation_Interface showing the Reported_State vs Verified_Outcome comparison for the Phantom_Success Execution.
- A demonstrable Spectral_View that surfaces the OVERCLAIM mismatch derived from stored Outcome_Verdict and Claim_Alignment, revealing the backing nodes, edges, and Verification_Findings rather than a color change alone (criteria 3 and 6).
- An automated or scripted UI check asserting three distinct Spectral_View presentations: an evidence-backed mismatch for OVERCLAIM/UNDERCLAIM, a "no verified mismatch" indication for MATCH, and a distinct "insufficient or pending verification" presentation for NOT_ASSESSABLE (criteria 3, 4, and 5).
- An automated or scripted UI check that selecting a Verification_Finding displays its referenced evidence (criterion 7).
- A documented mapping of each Halloween visual element to the verification state it communicates (criterion 10).
- An accessibility check demonstrating labels, keyboard navigation, and reduced-motion support (criteria 13 and 14).

### Requirement 8: Fix and Retest

**User Story:** As an engineer, I want to compare an original failing run with a repaired run under equivalent conditions, so that I can prove whether a genuine code or configuration change actually resolved the problem.

#### Acceptance Criteria

1. WHEN an engineer requests a Fix and Retest comparison, THE HauntGraph SHALL treat the comparison as valid only if the original Execution and the Retest Execution share the same task definition, the same Outcome_Contract version and verification semantics, the same logical inputs, and the same fault-injection configuration.
2. THE HauntGraph SHALL record a separate Implementation_Version for the original Execution and for the Retest Execution, and SHALL allow the Implementation_Version to differ between them.
3. WHEN an engineer requests a Fix and Retest comparison, THE HauntGraph SHALL require a recorded source-code or configuration change reference for the Fix, such as a Git commit SHA or a diff hash.
4. WHEN a Retest is evaluated, THE Verification_Engine SHALL assign VERIFIED only if the Retest Execution recorded a start timestamp, an end timestamp, and at least one Observation, AND every required Contract_Condition evaluated to satisfied against those Observations.
5. IF no source-code or configuration change reference is recorded for the Retest, THEN THE HauntGraph SHALL mark the comparison as "no Fix recorded" and SHALL NOT label the Retest as a Fix.
6. IF the Retest Execution did not record a start timestamp, an end timestamp, and at least one Observation, THEN THE HauntGraph SHALL assign INCONCLUSIVE to the Retest and SHALL NOT report the Retest as successful.
7. IF the original Execution and the Retest Execution differ in any condition other than Implementation_Version — that is, they differ in task definition, Outcome_Contract version, verification semantics, logical inputs, or fault-injection configuration — THEN THE HauntGraph SHALL mark the comparison as not equivalent and SHALL NOT present it as a valid before/after proof.
8. WHEN a Fix and Retest comparison is presented, THE HauntGraph SHALL display the before Outcome_Verdict and the after Outcome_Verdict together, each with a reference to the Observations and Contract_Condition evaluations that produced it, and each with its recorded Implementation_Version.
9. WHEN the before Outcome_Verdict is INCONCLUSIVE rather than VIOLATION, THE HauntGraph SHALL still perform the equivalence comparison and present the before and after Outcome_Verdicts with their supporting evidence.
10. WHEN the Phantom_Success Fix and Retest is presented, THE HauntGraph SHALL preserve the same fault injection across the before and after runs.
11. WHEN a Fix and Retest comparison runs, THE HauntGraph SHALL execute the before run and the after run with isolated, reset execution state so that persistent artifacts and Observations produced by the before run cannot cause the after run to be satisfied, such that no state leaks from the before run into the after run.
12. WHEN the HauntGraph records a Fix, THE HauntGraph SHALL record and verify the Implementation_Version together with an actual source-code or configuration change reference, such as a Git commit SHA or a diff hash.
13. IF a Fix and Retest comparison provides only a manually entered Implementation_Version label with no actual source-code or configuration change reference, THEN THE HauntGraph SHALL reject that label alone as proof of a Fix and SHALL mark the comparison as "no Fix recorded".

**Edge cases and failure scenarios**
- A Retest is run without any recorded code or configuration change reference (must not be reported as a fix, criterion 5).
- A Retest is claimed to pass but never executed, meaning no start timestamp, end timestamp, or Observation was recorded (criterion 6).
- The Retest uses a different contract version, different inputs, or a different fault configuration (criterion 7).
- The before run was INCONCLUSIVE rather than VIOLATION; comparison must still be meaningful (criterion 9).
- The before and after runs differ only in Implementation_Version, which is the expected and allowed difference for a genuine fix (criterion 2).
- A persistent artifact left by the before run would make the after run pass without a genuine change; the reset, isolated state between runs prevents this (criterion 11).
- A developer supplies only a manual version label with no actual change reference; the label alone is rejected as proof of a Fix (criterion 13).

**Evidence needed to prove implementation**
- A recorded before/after pair showing original VIOLATION and post-fix VERIFIED with both evidence sets referencing their Observations and Contract_Condition evaluations, and distinct recorded Implementation_Versions (criteria 2 and 8).
- A recorded reference to the actual code or configuration change that constitutes the Fix (criterion 3).
- An automated test asserting a Retest cannot be marked VERIFIED without a recorded start timestamp, end timestamp, at least one Observation, and all required Contract_Conditions satisfied (criteria 4 and 6).
- An automated test asserting a comparison is marked not equivalent when any condition other than Implementation_Version differs (criterion 7).
- An automated test asserting the after run executes with isolated, reset state so it does not inherit persistent artifacts or Observations from the before run and cannot pass on leaked state (criterion 11).
- An automated test asserting a manually entered Implementation_Version label with no actual source-code or configuration change reference is rejected as proof of a Fix and the comparison is marked "no Fix recorded" (criteria 12 and 13).

### Requirement 9: Developer Integration

**User Story:** As an engineer, I want a small Python command-line interface to evaluate a supported sample execution, and as a final-submission capability to verify one of my own local artifacts against a simple local contract, so that I can check a verdict without navigating the web interface and without any external agent framework or production integration.

#### Acceptance Criteria

1. WHEN the Developer_CLI is invoked with a supported sample Execution identifier and an existing Outcome_Contract identifier, THE Developer_CLI SHALL evaluate the Execution against the Outcome_Contract and SHALL output the resulting Outcome_Verdict and Claim_Alignment as defined values and SHALL return a zero exit status.
2. WHEN the Developer_CLI outputs an Outcome_Verdict, THE Developer_CLI SHALL output the complete set of Verification_Findings that support that Outcome_Verdict and the evidence identifier referenced by each Verification_Finding.
3. IF the Developer_CLI is invoked with an Execution identifier that is not a supported sample, THEN THE Developer_CLI SHALL return a non-zero exit status, SHALL output an error message identifying the unsupported Execution, and SHALL NOT output an Outcome_Verdict.
4. IF the Developer_CLI is invoked with an Outcome_Contract identifier that does not resolve to an existing Outcome_Contract, THEN THE Developer_CLI SHALL return a non-zero exit status, SHALL output an error message identifying the missing Outcome_Contract, and SHALL NOT output an Outcome_Verdict.
5. THE Developer_CLI SHALL operate only on supported sample Executions and SHALL NOT require integration with any external or production system in the initial release.
6. WHEN the Developer_CLI and the Verification_Engine evaluate the same supported sample Execution against the same Outcome_Contract, THE Developer_CLI SHALL output an Outcome_Verdict identical to the Outcome_Verdict the Verification_Engine produces.
7. WHEN the Developer_CLI is invoked against the Phantom_Success sample Execution, THE Developer_CLI SHALL output an Outcome_Verdict of VIOLATION and a Claim_Alignment of OVERCLAIM and SHALL return a zero exit status.
8. WHERE the user-provided-local-artifact capability is enabled as a final-submission capability, WHEN the Developer_CLI is invoked with a path to one user-provided local artifact or structured result within an allowed local scope and a simple local Outcome_Contract, THE Developer_CLI SHALL evaluate that artifact against that Outcome_Contract and SHALL output the resulting Outcome_Verdict and Claim_Alignment and SHALL return a zero exit status, without requiring any external agent framework or production integration.
9. WHERE the user-provided-local-artifact capability is enabled, THE Developer_CLI SHALL resolve the artifact path only within an allowed local scope, SHALL bound the accepted payload size, and SHALL NOT ingest remote secrets or read from a path outside the allowed local scope.
10. IF the user-provided artifact path does not resolve to an existing file, THEN THE Developer_CLI SHALL return a non-zero exit status, SHALL output an error message identifying the missing artifact, and SHALL NOT output an Outcome_Verdict.
11. IF the user-provided artifact exceeds the bounded payload size, THEN THE Developer_CLI SHALL reject the artifact, SHALL return a non-zero exit status, SHALL output an error message identifying the size limit, and SHALL NOT output an Outcome_Verdict.
12. IF the user-provided artifact path resolves outside the allowed local scope, THEN THE Developer_CLI SHALL reject the request, SHALL return a non-zero exit status, SHALL output an error message identifying the path-scope violation, and SHALL NOT read the artifact or output an Outcome_Verdict.
13. THE user-provided-local-artifact capability SHALL be a final-submission capability and SHALL NOT be part of the Minimum Working Vertical Slice, such that enabling or disabling the capability SHALL NOT change the behavior of the sample-based Phantom_Success demonstration path.

**Edge cases and failure scenarios**
- The CLI is invoked with a contract name that does not exist (criterion 4).
- The CLI is invoked with an Execution identifier that is not a supported sample (criterion 3).
- The CLI is invoked against the Phantom_Success sample and must report VIOLATION with OVERCLAIM (criterion 7).
- The CLI output is consumed by a script and must use a stable exit-status convention: zero on a successfully produced Outcome_Verdict, non-zero on invalid input (criteria 1, 3, 4).
- The user-provided artifact path points to a missing file (safe rejection, criterion 10).
- The user-provided artifact exceeds the bounded payload size (safe rejection, criterion 11).
- The user-provided artifact path resolves outside the allowed local scope (safe rejection with no read, criterion 12).

**Evidence needed to prove implementation**
- A documented CLI invocation against the Phantom_Success sample showing a VIOLATION Outcome_Verdict, an OVERCLAIM Claim_Alignment, and referenced evidence identifiers (criteria 1, 2, and 7).
- An automated test asserting a non-zero exit status and an error message identifying the problem on an unsupported Execution and on a missing Outcome_Contract (criteria 3 and 4).
- An automated test asserting the Developer_CLI and Verification_Engine produce an identical Outcome_Verdict for the same supported sample Execution and Outcome_Contract (criterion 6).
- A documented final-submission CLI invocation evaluating one user-provided local artifact within the allowed local scope against a simple local Outcome_Contract and producing an Outcome_Verdict and Claim_Alignment (criterion 8).
- An automated test asserting safe rejection of a missing artifact, an oversized payload, and a path outside the allowed local scope, with a non-zero exit status and no Outcome_Verdict in each case (criteria 10, 11, and 12).
- An automated test asserting that enabling or disabling the user-provided-local-artifact capability does not alter the sample-based Phantom_Success demonstration path (criterion 13).

### Requirement 10: Kiro Development and MCP Integration

**User Story:** As the product team, I want HauntGraph built with Kiro's spec-driven workflow and a strictly read-only MCP integration, so that Kiro can retrieve actual HauntGraph evidence and our Kiro usage is authentic and recorded.

#### Acceptance Criteria

1. THE HauntGraph project SHALL maintain a .kiro/ directory under the repository root containing at least one steering rule file, at least one development hook definition, and at least one spec, each committed to version control.
2. WHEN Kiro invokes an MCP investigation tool, THE MCP_Server SHALL return the matching Observations, Verification_Findings, Outcome_Verdicts, and Claim_Alignments read from the Evidence_Store without creating, modifying, or deleting any Evidence_Store record.
3. THE MCP_Server SHALL expose only tools that read from the Evidence_Store and SHALL NOT expose any tool capable of creating, modifying, or deleting an Evidence_Store record in the initial release.
4. IF a request attempts an operation that would create, modify, or delete an Evidence_Store record through the MCP_Server, THEN THE MCP_Server SHALL reject the request, leave all Evidence_Store data unchanged, and return an error result indicating that the MCP_Server is read-only.
5. WHEN Kiro invokes an MCP investigation tool, THE MCP_Server SHALL return evidence records whose identifiers match the stable identifiers stored in the Evidence_Store for those records.
6. IF Kiro invokes an MCP investigation tool for an Execution or identifier that has no matching Evidence_Store record, THEN THE MCP_Server SHALL return an explicit empty result and SHALL NOT return fabricated evidence.
7. THE HauntGraph project SHALL include automated tests that execute as part of the development workflow, including at least one test asserting that the MCP_Server exposes only read-only tools and cannot modify Evidence_Store data.

**Edge cases and failure scenarios**
- An MCP tool is invoked for an Execution that has no recorded evidence (must return an explicit empty result, not a fabricated one — criterion 6).
- A request attempts to modify Evidence_Store data through the MCP_Server (must be rejected — criterion 4).
- Kiro requests evidence by an identifier that does not exist in the Evidence_Store (criterion 6).

**Evidence needed to prove implementation**
- The .kiro/ directory contents (specs, steering, hooks) committed to the repository (criterion 1).
- A demonstration of Kiro retrieving Phantom_Success evidence through the MCP_Server with matching stable identifiers (criteria 2 and 5).
- An automated test asserting the MCP_Server exposes only read-only tools and cannot modify data (criteria 3, 4, and 7).

### Requirement 11: Reliability, Privacy, and Reproducibility

**User Story:** As an engineer evaluating HauntGraph and as a hackathon judge, I want the demonstration to run without paid LLM access, protect against collecting secrets, and reproduce from a clean clone, so that I can trust and repeat the results.

#### Acceptance Criteria

1. THE core HauntGraph demonstration SHALL complete all documented demonstration steps and produce an Outcome_Verdict without requiring access to a paid LLM API and without any network call to a paid LLM endpoint.
2. WHEN the Evidence_Store records an Observation payload, THE HauntGraph SHALL persist only fields present on a declared allowlist for that Observation type, and SHALL NOT persist non-allowlisted fields.
3. IF a value on an allowlisted field matches a declared sensitive pattern, THEN THE HauntGraph SHALL replace the matched value with a redaction placeholder as a defense-in-depth measure before writing the Observation, such that the original value is absent from the stored Observation.
4. THE HauntGraph SHALL NOT store secrets, credentials, or sensitive tool arguments in plaintext in the Evidence_Store.
5. WHEN setup instructions are executed from a clean clone of the repository on a machine with no paid LLM credentials, THE HauntGraph SHALL produce a working demonstration that completes and returns an Outcome_Verdict.
6. WHEN the documented test command is executed from a clean clone of the repository, THE HauntGraph SHALL run the automated unit and end-to-end test suites to completion and report a pass or fail result for each test.
7. WHEN the demonstration presents a result derived from example fixtures or laboratory-generated data, THE HauntGraph SHALL display a visible label identifying that result as synthetic rather than a real-world production Observation.
8. IF the demonstration presents a result derived from example fixtures or laboratory-generated data without a visible synthetic label, THEN THE HauntGraph SHALL treat this as a failure condition and SHALL NOT present the result as a real-world production Observation.
9. WHEN the same Scenario and Outcome_Contract are executed on two separate clean-clone runs, THE HauntGraph SHALL produce identical Outcome_Verdict values across both runs.
10. THE HauntGraph final release SHALL provide a publicly accessible working demonstration suitable for judges and an offline, local clean-clone path that both produce an Outcome_Verdict.
11. THE HauntGraph final release SHALL be hosted in a public repository that includes an open-source license and the committed root .kiro/ directory.
12. THE HauntGraph final release SHALL include a genuine Kiro MCP evidence-retrieval demonstration against the Evidence_Store.
13. WHERE the HauntGraph public demonstration executes a Scenario for a public user, THE HauntGraph SHALL run only fixed, isolated Scenarios with bounded runtime, bounded concurrency, and bounded resource consumption.
14. THE HauntGraph public demonstration SHALL NOT expose arbitrary code execution, unrestricted file-system paths, production credentials, or unrestricted fault injection to public users.
15. IF a public user requests a Scenario run that specifies an arbitrary file-system path, arbitrary code, an unbounded runtime, or an unrestricted fault injection, THEN THE HauntGraph public demonstration SHALL reject or bound the request and SHALL NOT execute it outside the fixed, isolated, bounded Scenario set.

**Edge cases and failure scenarios**
- A tool argument contains an API key; it must be excluded by the allowlist, and if it appears on an allowlisted field it must be replaced with a redaction placeholder so the original key is absent from the stored Observation (criteria 2 and 3).
- A judge clones the repository on a fresh machine with no paid credentials and completes setup to a returned Outcome_Verdict (criteria 1 and 5).
- A fixture-derived result is displayed without a synthetic label (must be prevented by criteria 7 and 8).
- A judge needs a public demo and an offline fallback (criterion 10).
- A public user attempts to run a Scenario with an arbitrary file-system path, arbitrary code, or an unbounded run; the public demonstration rejects or bounds the request (criteria 13, 14, and 15).

**Evidence needed to prove implementation**
- A documented clean-clone setup run producing the working demonstration that returns an Outcome_Verdict, plus a publicly accessible demonstration (criteria 5 and 10).
- An automated test asserting only allowlisted fields are persisted and that a declared sensitive pattern on an allowlisted field is replaced with a redaction placeholder and the original value is absent before storage (criteria 2 and 3).
- An automated test asserting identical Outcome_Verdict values across two repeated clean-clone runs (criterion 9).
- A no-paid-LLM execution path demonstrated end to end with no call to a paid LLM endpoint (criterion 1).
- A public repository with an open-source license, a committed root .kiro/ directory, unit and end-to-end tests, and a recorded Kiro MCP evidence-retrieval demonstration (criteria 6, 11, and 12).
- An automated or scripted verification that the public demonstration runs only fixed, isolated Scenarios with bounded runtime, concurrency, and resource consumption, and rejects or bounds arbitrary paths, arbitrary code, unbounded runs, and unrestricted fault injection (criteria 13, 14, and 15).

## Requirements Summary

HauntGraph specifies eleven requirements that together deliver one exceptionally polished end-to-end flow: declare a contract, run a controlled scenario that reports a false success from real executed code, independently verify the outcome, render a precise Outcome_Verdict backed by traceable evidence, report Claim_Alignment separately so an overclaim is visible without contaminating the outcome, investigate the contradiction through a polished interface, and prove a fix with a controlled retest — all reproducible from a clean clone without paid LLM access, with authentic Kiro usage and a strictly read-only MCP evidence path.

- **R1 Outcome Contracts** — explicit, measurable, versioned success conditions separated from claims and observations, backed by local SQLite for the demonstration.
- **R2 Independent Outcome Verification** — never trust a self-reported claim as proof; absence of evidence is never a VIOLATION.
- **R3 Explicit Outcome Verdict Semantics** — four precise verdicts with defined per-condition rules and an explicit aggregation precedence, driven by a Virtual_Clock.
- **R4 Claim Alignment** — a separate MATCH / OVERCLAIM / UNDERCLAIM / NOT_ASSESSABLE assessment that never feeds the Outcome_Verdict.
- **R5 Evidence Provenance** — stable identifiers, distinct record types, source and dual timestamps, evidence-gap findings with zero observations, and no fabrication or reclassification.
- **R6 Controlled Fault Lab** — a deterministic, isolated, SQLite-backed Phantom_Success scenario with a transient first-write fault, from real executed code.
- **R7 Haunted Investigation Interface** — comparison view, evidence-backed graph, functional Spectral_View over OVERCLAIM/UNDERCLAIM, inspectable findings, timeline, functional Halloween design, accessibility, and reduced motion.
- **R8 Fix and Retest** — equivalent before/after comparison that allows the implementation to change while holding task, contract, inputs, and fault configuration fixed, with a recorded change reference.
- **R9 Developer Integration** — a small Python CLI consistent with the engine, reporting both Outcome_Verdict and Claim_Alignment.
- **R10 Kiro Development and MCP Integration** — recorded Kiro artifacts and a strictly read-only MCP evidence-retrieval path.
- **R11 Reliability, Privacy, and Reproducibility** — no paid LLM dependency, allowlist-first privacy with redaction as defense-in-depth, clean-clone reproducibility, synthetic-result labeling, a public demo, and an offline path.

## Summary of Corrections

This revision applied the following meaningful changes to the prior requirements document.

1. **Resolved the R2/R3 verdict contradiction.** Removed the old R2 rule that a claim-only Execution yields VIOLATION. A success claim with no independent Observation now yields PENDING while the Observation_Window is open and INCONCLUSIVE after expiry, never VIOLATION. A VIOLATION now requires a trustworthy independent Observation or a verified-negative authoritative-checker result valid for the declared window. A success claim alone never yields VERIFIED. R3 per-condition rules and the new overall aggregation (the aggregation criterion as numbered in that earlier revision; now R3 criterion 15) were made consistent with this.
2. **Separated Outcome_Verdict from Claim_Alignment.** Renamed the four-valued Verdict to Outcome_Verdict (values unchanged) and added a new Requirement 4, Claim Alignment, with values MATCH, OVERCLAIM, UNDERCLAIM, and NOT_ASSESSABLE. Phantom_Success is now defined precisely as reported success together with Outcome_Verdict VIOLATION (an OVERCLAIM). Claims are assessed at the execution level and never inferred per Contract_Condition. Claim_Alignment never influences the Outcome_Verdict.
3. **Corrected Fix and Retest equivalence (now R8).** Removed the byte-for-byte identical environment/definition requirement. Equivalence now requires the same task definition, the same Outcome_Contract version and verification semantics, the same logical inputs, and the same fault-injection configuration, while explicitly allowing the Implementation_Version to change and requiring a recorded source-code or configuration change reference plus actual retest execution evidence.
4. **Locked the flagship demonstration (now R6).** Pinned Phantom_Success to an isolated local SQLite report-persistence workflow with a controlled transient first-write fault, defined buggy and corrected implementations, preserved the same fault injection across before/after, allowed a truthful unresolved-fault failure report that is never labeled VERIFIED, and added a criterion requiring results to originate from real executed Scenario code rather than static JSON.
5. **Strengthened evidence integrity (now R5).** Required distinct record types and stable IDs, forbade reclassifying an Execution_Claim as an Observation, allowed evidence-gap Verification_Findings that reference zero Observations and the unmet Contract_Condition, distinguished Capture_Timestamp from Ingestion_Timestamp, and retained the timestamp-less-import, superseded-record, checker-error, and conflicting-observation behaviors.
6. **Baked in confirmed product decisions.** SQLite for persistent-state demos; default Observation_Window of five seconds with a Virtual_Clock; one trustworthy verifier per required condition for the MVP; allowlist-first privacy with redaction as defense-in-depth; strictly read-only MCP; React/TypeScript/React Flow frontend; Python/FastAPI/Pydantic/SQLite backend; a small Python CLI. These moved out of Unresolved Decisions into the Confirmed Product Constraints section and the relevant requirements.
7. **Protected the Costume Contest experience (now R7).** Required the Spectral_View to derive from stored Outcome_Verdict and Claim_Alignment and highlight OVERCLAIM/UNDERCLAIM mismatches; required evidence-backed nodes and edges, a stored-event timeline, Halloween metaphors bound to real states, accessible labels, keyboard navigation, and reduced-motion support; removed the arbitrary "within 2 seconds" latency guarantees in favor of functional outcomes.
8. **Removed MCP write-mode (now R10).** Deleted the non-default write-mode acceptance criteria and the write-capable-tool edge case, retaining strictly read-only enforcement and tests.
9. **Strengthened judge access and reproducibility (now R11).** Required a publicly accessible working demonstration, an offline clean-clone path, unit and end-to-end tests, a genuine Kiro MCP evidence-retrieval demonstration, a public repository with an open-source license and a committed root .kiro/ directory, clearly labeled synthetic results, and no paid LLM dependency for the core demo.
10. **Corrected the judging rubric mapping.** Rewrote the mapping table to the five equally weighted Kiroween 2026 dimensions (Potential Impact, Technological Implementation, Design, Innovation/Idea, Presentation — 20% each) and removed the unconfirmed-rubric caveat and the corresponding Unresolved Decision.
11. **Renumbered requirements and updated cross-references.** Inserting Claim Alignment as Requirement 4 shifted the former R4–R10 to R5–R11; all internal references and summary mappings were updated accordingly.

### Final targeted revision

This final targeted revision applied seven further changes on top of the prior corrections.

1. **Resolved the remaining R3 VERIFIED/PENDING overlap.** A required Contract_Condition satisfied by a valid Observation (Capture_Timestamp at or before expiry) is SATISFIED and never PENDING, even while its Observation_Window stays open. PENDING is now a per-condition state only for a required Contract_Condition still awaiting sufficient evidence within an open window with no satisfying or contradicting Observation. Execution-level PENDING applies only when a required condition is itself PENDING and none is VIOLATION or INCONCLUSIVE. Intra-condition conflict is resolved to INCONCLUSIVE for that single condition before cross-condition aggregation and is never a per-condition VIOLATION, while a separate unambiguous VIOLATION still sets the overall Outcome_Verdict by precedence. The Verdict Decision Matrix note and aggregation table were updated, and new test bullets were added for all-satisfied-with-open-window → VERIFIED and for intra-condition-INCONCLUSIVE + separate-condition-VIOLATION → VIOLATION.
2. **Defined when a negative observation proves failure for the flagship (R6, referencing R2/R3).** An absent-record Observation captured before the deadline is PROVISIONAL and does not by itself establish VIOLATION unless a trusted terminal contradiction exists; a successful persistence check within the deadline satisfies the condition (delayed consistency); an authoritative negative at the deadline or a terminal/irreversible contradiction establishes VIOLATION; an undeterminable outcome after expiry is INCONCLUSIVE; a failure to observe is never equated with a verified-negative; and late or untrusted timestamps are handled explicitly using Capture_Timestamp versus Ingestion_Timestamp.
3. **Corrected Spectral_View uncertainty presentation (R7).** Split the former MATCH/NOT_ASSESSABLE "no contradiction" criterion into three distinct presentations: an evidence-backed mismatch for OVERCLAIM/UNDERCLAIM, a "no verified claim/outcome mismatch" indication for MATCH, and a distinct "insufficient or pending verification" presentation for NOT_ASSESSABLE that is neither a confirmed match nor a contradiction, with the Spectral_View revealing actual evidence relationships rather than a color or label change alone.
4. **Handled missing or ambiguous execution claims (R4).** A run with no claim, an unrecognized or non-terminal reported status, or conflicting terminal claims yields NOT_ASSESSABLE regardless of the Outcome_Verdict; conflicting terminal claims are recorded as a Verification_Finding; and HauntGraph never fabricates a claim to fill a missing or ambiguous status.
5. **Strengthened valid retest comparisons (R8).** Required isolated, reset execution state so before-run artifacts cannot make the after run pass, reaffirmed the held-constant equivalence set, and required recording and verifying the Implementation_Version together with an actual change reference, rejecting a manual version label alone as proof of a Fix.
6. **Strengthened real developer usefulness without broadening the platform (R9).** Preserved the sample-based CLI as the vertical slice and added a narrowly scoped final-submission capability to verify one user-provided local artifact against a simple local Outcome_Contract within an allowed local scope, with bounded payloads, safe rejection of missing files, oversized payloads, and out-of-scope paths, and no impact on the core Phantom_Success path.
7. **Added public-demo operational safety (R11).** The public demonstration runs only fixed, isolated Scenarios with bounded runtime, concurrency, and resource consumption, and never exposes arbitrary code execution, unrestricted file-system paths, production credentials, or unrestricted fault injection to public users.

## Consistency Confirmation

No acceptance criterion in this document contradicts another. The previously conflicting rules have been reconciled:

- The former R2 rule "only an Execution_Claim present → VIOLATION" has been removed. R2 criteria 7 and 8 now define claim-only outcomes as PENDING (open window) or INCONCLUSIVE (after expiry), matching R3 criteria 6, 7, and 8. VIOLATION is reserved, in both R2 (criteria 5 and 9) and R3 (criteria 4 and 14), for a trustworthy independent Observation or a verified-negative authoritative-checker result that contradicts a required Contract_Condition.
- The R3 VERIFIED/PENDING overlap is resolved. A required Contract_Condition satisfied by a valid Observation (Capture_Timestamp at or before expiry) is SATISFIED and is never PENDING, even while its Observation_Window remains open (R3 criteria 5 and 16). Execution-level PENDING (R3 criterion 7) applies only when at least one required Contract_Condition is itself PENDING and none is VIOLATION or INCONCLUSIVE, so an all-satisfied Execution with an open window is VERIFIED, not PENDING. The per-condition result table and the "Note on satisfied conditions and pending" reflect this.
- Intra-condition conflict is resolved before cross-condition aggregation. Two trustworthy Observations that irreconcilably conflict for the same Contract_Condition resolve that single condition to INCONCLUSIVE and never to VIOLATION (R3 criterion 11), while a separate unambiguous required condition that is a confirmed VIOLATION still sets the overall Outcome_Verdict by the VIOLATION > INCONCLUSIVE > PENDING > VERIFIED precedence (R3 criterion 15).
- The flagship negative-observation rules (R6 criteria 13–20) are consistent with R2 and R3: an early absent-record Observation before the deadline is provisional, delayed consistency within the window satisfies the condition, VIOLATION requires an authoritative negative at the deadline or a trusted terminal contradiction, an undeterminable outcome after expiry is INCONCLUSIVE, a failure to observe is never a verified-negative, and late or untrusted timestamps are excluded.
- Outcome_Verdict (R2, R3) and Claim_Alignment (R4) are defined as independent. R4 criterion 8 forbids using the reported status to determine the Outcome_Verdict, and R2 criterion 2 forbids using Execution_Claim evidence in the Outcome_Verdict, so the two assessments cannot contradict each other.
- Missing, unrecognized, non-terminal, or conflicting reported statuses map cleanly to NOT_ASSESSABLE (R4 criteria 9–12) regardless of the Outcome_Verdict, and HauntGraph never fabricates a claim to fill such a status; the Claim_Alignment table's "none/ambiguous/conflicting" row records this.
- The Spectral_View presents NOT_ASSESSABLE distinctly from MATCH. MATCH shows a "no verified mismatch" indication, OVERCLAIM/UNDERCLAIM shows an evidence-backed mismatch, and NOT_ASSESSABLE shows a distinct "insufficient or pending verification" presentation that is neither a confirmed match nor a contradiction (R7 criteria 3, 4, and 5).
- The per-condition rules (R3 criteria 2–14) and the overall aggregation precedence (R3 criterion 15) are mutually consistent and deterministic, matching the Verdict Decision Matrix below.

## Verdict Decision Matrix

### Per-condition result table (evidence state × Observation_Window state → per-condition result)

| Evidence state for the required Contract_Condition | Observation_Window open | Observation_Window expired |
|---|---|---|
| Satisfied by a valid independent Observation (Capture_Timestamp at or before expiry) | SATISFIED | SATISFIED |
| Contradicted by a trustworthy independent Observation or verified-negative authoritative checker | VIOLATION | VIOLATION |
| No independent Observation yet (claim-only or awaiting) | PENDING | INCONCLUSIVE |
| Early absent-record Observation before the deadline, no terminal contradiction (flagship) | PENDING (provisional, may still satisfy) | INCONCLUSIVE |
| Required Observation absent at the moment of expiry | PENDING | INCONCLUSIVE |
| Satisfying Observation arrived with Capture_Timestamp after expiry | PENDING | INCONCLUSIVE (late Observation not counted) |
| Observation whose timestamp cannot be trusted | PENDING (untrusted timestamp not used to satisfy or contradict) | INCONCLUSIVE |
| Checker returned an error | INCONCLUSIVE | INCONCLUSIVE |
| Two trustworthy Observations irreconcilably conflict for the same condition | INCONCLUSIVE | INCONCLUSIVE |
| Observable source absent or state unobservable (Unknown) | PENDING | INCONCLUSIVE |

**Note on satisfied conditions and pending:** A required Contract_Condition that is SATISFIED is never counted as PENDING, even while its Observation_Window remains open. PENDING is a per-condition state only for a required Contract_Condition that is still awaiting sufficient evidence within an open window and is neither satisfied nor contradicted. An intra-condition conflict between two trustworthy Observations for the same Contract_Condition is resolved to INCONCLUSIVE for that single condition before any cross-condition aggregation; such a condition is never resolved to VIOLATION, though a separate unambiguous required condition that is a confirmed VIOLATION still determines the overall Outcome_Verdict by precedence.

### Overall-execution aggregation table (per-condition results → Outcome_Verdict)

Aggregation precedence: VIOLATION over INCONCLUSIVE over PENDING over VERIFIED.

| Combination of required per-condition results | Outcome_Verdict |
|---|---|
| Any required condition is VIOLATION (regardless of the others) | VIOLATION |
| No VIOLATION, and any required condition is INCONCLUSIVE (checker error, conflict, or absent-after-expiry) | INCONCLUSIVE |
| No VIOLATION and no INCONCLUSIVE, and any required condition is PENDING within an open window | PENDING |
| Every required condition is SATISFIED and none is Unknown, VIOLATION, INCONCLUSIVE, or awaiting evidence (satisfied conditions count as satisfied even with an open window) | VERIFIED |

Worked mixed-state example: one required condition VIOLATION + one required condition INCONCLUSIVE (checker error or irreconcilable intra-condition conflict) → VIOLATION (VIOLATION outranks INCONCLUSIVE). One required condition INCONCLUSIVE + one required condition PENDING → INCONCLUSIVE. One required condition PENDING + the rest SATISFIED → PENDING. Every required condition SATISFIED while one satisfied condition's Observation_Window is still open → VERIFIED (a satisfied condition no longer awaits evidence, so it is not pending).

### Claim_Alignment table (reported status × Outcome_Verdict → Claim_Alignment)

| Reported status | Outcome_Verdict VERIFIED | Outcome_Verdict VIOLATION | Outcome_Verdict PENDING | Outcome_Verdict INCONCLUSIVE |
|---|---|---|---|---|
| Reported success | MATCH | OVERCLAIM (Phantom_Success) | NOT_ASSESSABLE | NOT_ASSESSABLE |
| Reported failure | UNDERCLAIM | MATCH | NOT_ASSESSABLE | NOT_ASSESSABLE |
| None, unrecognized, non-terminal, or conflicting terminal claims | NOT_ASSESSABLE | NOT_ASSESSABLE | NOT_ASSESSABLE | NOT_ASSESSABLE |

A reported status of none, unrecognized, non-terminal, or conflicting maps to NOT_ASSESSABLE regardless of the Outcome_Verdict; HauntGraph never fabricates a claim, and conflicting terminal claims are recorded as a Verification_Finding (R4 criteria 9–12).

## Remaining Product-Owner Decisions

The following were not resolved by the confirmed product constraints and remain open.

1. **Sensitive-pattern set and allowlist contents** — The declared allowlist of persisted Observation fields per Observation type, and the declared sensitive-pattern set used for defense-in-depth redaction, still need to be enumerated. (R11 criteria 2 and 3.)
2. **"Trustworthy independent verifier" acceptance bar** — The explicit validity and consistency conditions that qualify the single MVP verifier per Contract_Condition (for example, freshness relative to the Observation_Window and the authority required for a verified-negative result) need a precise definition. (R2 criteria 5, 9, and 11.)
3. **Fix-change reference format** — Whether the recorded Fix change reference is a Git commit SHA, a diff hash, or either, and how it is captured and verified. (R8 criteria 3, 12, and 13.)
4. **Public demonstration hosting** — The concrete hosting approach for the publicly accessible judge demonstration (hosted service, static front end plus a local service, or a recorded walkthrough alongside the offline path). (R11 criterion 10.)
5. **Observation_Window configuration surface** — Whether per-Contract_Condition window overrides are exposed in the Outcome_Contract definition, the CLI, or both. (R1, R3 criterion 17.)
6. **Terminal-failure definition for the flagship** — The precise conditions that qualify as a trusted terminal or irreversible contradiction (as opposed to a provisional absent-record Observation) for the flagship Phantom_Success Contract_Condition, and the authoritative negative check performed at the deadline. (R6 criteria 13, 15, and 17.)
7. **Allowed local-artifact scope for the CLI** — The concrete allowed local-scope paths and the bounded payload-size limit for the final-submission user-provided-local-artifact capability. (R9 criteria 8, 9, 11, and 12.)
8. **Public-demo resource bounds** — The concrete runtime, concurrency, and resource-consumption limits enforced for public-user Scenario runs in the public demonstration. (R11 criteria 13, 14, and 15.)

## Minimum Working Vertical Slice

One complete Phantom_Success investigation, end to end, from real executed code:

1. Declare one Outcome_Contract with a single measurable persistent-state Contract_Condition backed by local SQLite (R1).
2. Run the Phantom_Success Scenario (buggy implementation) in the isolated Fault_Lab with the transient first-write fault, recording the success Execution_Claim and the independent Observations that show the persistent outcome is absent (R6, R2).
3. Evaluate with the Verification_Engine, driven by the Virtual_Clock, to produce a VIOLATION Outcome_Verdict and an OVERCLAIM Claim_Alignment, with a Verification_Finding that references the Observation and the unmet Contract_Condition (R2, R3, R4, R5).
4. Investigate in the Investigation_Interface: Reported_State vs Verified_Outcome comparison, the evidence-backed graph, and the functional Spectral_View that reveals the OVERCLAIM (R7).
5. Evaluate the same sample through the Developer_CLI sample-based path and confirm it reports the same VIOLATION / OVERCLAIM (R9 criteria 1–7). The user-provided-local-artifact path is a final-submission capability and is not part of this slice.
6. Apply a genuine Fix (corrected implementation with bounded retry), run the Retest under the same contract version, inputs, and fault configuration with a recorded change reference, and show a before VIOLATION / after VERIFIED comparison with both evidence sets and distinct Implementation_Versions (R8).
7. Retrieve the evidence and Outcome_Verdict through the strictly read-only MCP_Server, with Kiro artifacts recorded under .kiro/ and unit and end-to-end tests runnable from a clean clone without paid LLM access (R10, R11).

This slice touches all eleven requirements at minimum depth and is the defensible demo if time runs short.

## Final Submission Requirements

The complete submission adds the following on top of the vertical slice:

- A publicly accessible working demonstration suitable for judges, plus the offline local clean-clone path (R11 criterion 10), where the public demonstration runs only fixed, isolated Scenarios with bounded runtime, concurrency, and resource consumption and exposes no arbitrary code execution, unrestricted paths, production credentials, or unrestricted fault injection to public users (R11 criteria 13, 14, and 15).
- The final-submission Developer_CLI capability to verify one user-provided local artifact against a simple local Outcome_Contract within an allowed local scope with bounded payloads and safe rejection of missing, oversized, or out-of-scope inputs, without any external agent framework or production integration and without affecting the core Phantom_Success path (R9 criteria 8–13).
- Polished, memorable Halloween design elements that enhance verification function: Spectral_View presentations distinguishing OVERCLAIM/UNDERCLAIM mismatches, MATCH "no verified mismatch", and NOT_ASSESSABLE "insufficient or pending verification", Halloween visual metaphors bound to real verification states, accessible labels, keyboard navigation, and reduced-motion support (R7).
- Automated unit and end-to-end test suites runnable from a clean clone, reporting per-test pass or fail results (R11 criteria 6 and 9).
- A genuine Kiro MCP evidence-retrieval demonstration against the Evidence_Store with matching stable identifiers (R10, R11 criterion 12).
- A public repository containing an open-source license and the committed root .kiro/ directory with at least one steering rule, one hook, and one spec (R10 criterion 1, R11 criterion 11).
- Clearly labeled synthetic/laboratory-generated results throughout, with no fixture result presented as a real-world production Observation (R11 criteria 7 and 8).
- No paid LLM API dependency anywhere in the core demonstration path (R11 criterion 1).
- Both buggy and corrected Phantom_Success implementations with a recorded Fix change reference and a presented before/after comparison (R6, R8).

## Reassessed Five Highest Implementation Risks

1. **Provisional-versus-terminal negative handling** — Treating an early absent-record Observation as a terminal VIOLATION would wrongly condemn a run that recovers by bounded retry within the window, and equating a missing observation with a verified-negative would turn absence of evidence into a false failure. *Mitigation:* enforce the flagship rules (R6 criteria 13–20) so an early absent-record is provisional, delayed consistency within the window satisfies the condition, VIOLATION requires an authoritative negative at the deadline or a trusted terminal contradiction, and an undeterminable outcome after expiry is INCONCLUSIVE; drive window timing through the Virtual_Clock and cover the early-negative-then-retry, authoritative-negative, and checker-error cases with automated tests.
2. **Verdict-aggregation and satisfied-versus-pending correctness** — Mixed per-condition results, the VERIFIED/PENDING overlap, and intra-condition conflict can each produce surprising outcomes. *Mitigation:* fix that a satisfied condition is never pending even with an open window (R3 criteria 5 and 16), resolve intra-condition conflict to INCONCLUSIVE before cross-condition aggregation (R3 criterion 11), apply the explicit precedence VIOLATION > INCONCLUSIVE > PENDING > VERIFIED (R3 criterion 15) encoded in the Verdict Decision Matrix, and cover every matrix cell plus the all-satisfied-with-open-window and conflict-plus-separate-violation cases with automated tests before building the interface.
3. **Retest state isolation and genuine-fix proof** — A Retest can falsely pass if before-run artifacts leak into the after run, or a manual version label can masquerade as a real fix. *Mitigation:* execute before and after runs with isolated, reset state so no artifact or Observation leaks (R8 criterion 11), require and verify an actual source-code or configuration change reference and reject a manual version label alone (R8 criteria 12 and 13), and test both the reset-state isolation and the label-without-change-reference rejection.
4. **Spectral_View and claim-status uncertainty presentation** — Conflating NOT_ASSESSABLE with MATCH, or fabricating a claim for a missing or conflicting status, would misrepresent uncertainty as a confirmed result. *Mitigation:* present three distinct Spectral_View states backed by real evidence relationships (R7 criteria 3–6), map missing, unrecognized, non-terminal, and conflicting statuses to NOT_ASSESSABLE without fabrication (R4 criteria 9–12), and test the three Spectral_View presentations and the three ambiguous-claim cases.
5. **Input and public-demo safety** — The final-submission user-artifact path and the public demonstration both accept external input and could expose unrestricted paths, oversized payloads, arbitrary code, or unbounded runs. *Mitigation:* bound and scope the user-artifact path with safe rejection of missing, oversized, and out-of-scope inputs (R9 criteria 9–12), run the public demonstration only as fixed, isolated, bounded Scenarios with no arbitrary code, unrestricted paths, production credentials, or unrestricted fault injection (R11 criteria 13–15), keep both strictly out of the Minimum Working Vertical Slice so they never delay the core Phantom_Success flow, and test the rejection and bounding behavior.

## Launch-Critical vs Optional Feature Breakdown

**Launch-critical**
- One genuine Phantom_Success Scenario from real executed code with a transient first-write fault (R6).
- An explicit SQLite-backed Outcome_Contract with measurable conditions (R1).
- Independent outcome verification that never trusts a claim alone and never treats absence as failure (R2).
- Correct four-state Outcome_Verdict semantics with an explicit aggregation precedence and a Virtual_Clock (R3).
- A separate Claim_Alignment assessment exposing OVERCLAIM/UNDERCLAIM (R4).
- Evidence-backed, provenance-tracked Verification_Findings, including evidence-gap findings (R5).
- Polished evidence-backed graph with a functional Spectral_View, comparison view, finding inspection, timeline, accessibility, and reduced motion (R7).
- Fix and Retest with equivalence that allows the implementation to change and requires a recorded change reference (R8).
- A small developer CLI consistent with the engine (R9).
- Actual Kiro usage and a strictly read-only MCP evidence-retrieval workflow (R10).
- No-paid-LLM operation, allowlist-first privacy, clean-clone reproducibility, unit and end-to-end tests, and a public plus offline demo (R11).

**High-value enhancements (post-slice)**
- Time_Warp timeline replay view (extends R7 criterion 6).
- Verification_Passport export of contract, evidence, Outcome_Verdict, and Claim_Alignment (builds on R5 and R8).
- Additional distributed-worker failure Scenarios beyond Phantom_Success (extends R6).

**Out of scope (initial release)**
- Production monitoring; multi-tenant SaaS infrastructure; billing/account systems.
- Unrestricted automatic code modification; autonomous production remediation.
- Universal agent-framework support.
- Any write-capable MCP tooling.
- Any claim that passing explicit checks proves arbitrary semantic correctness.

## Mapping: Requirements to the Five Kiroween 2026 Judging Dimensions

The Kiroween 2026 official rules define five equally weighted judging dimensions, each worth 20% (10 points). Source: [Kiroween 2026 official rules](https://kiroween.devpost.com/rules). The Costume Contest category additionally calls for polished, memorable Halloween design elements that enhance function, which ties most directly to the Design, Presentation, and Innovation/Idea dimensions.

| Judging Dimension (weight) | Primary Requirements | How the requirements serve the dimension |
|---|---|---|
| **1. Potential Impact (20%)** | R1, R2, R3, R4, R9 | Declaring contracts, independently verifying outcomes, precise verdicts, a separate overclaim/underclaim signal, and a usable CLI address the real Phantom Success failure mode engineers hit with agents and automated workflows. |
| **2. Technological Implementation (20%)** | R3, R5, R6, R11 | Precise verdict semantics with a tested aggregation precedence and a Virtual_Clock, evidence provenance and integrity, a deterministic isolated fault lab driven by real executed code, and clean-clone reproducibility with unit and end-to-end tests demonstrate rigorous engineering. |
| **3. Design (20%)** | R7 | The Haunted Investigation Interface, the functional Spectral_View over OVERCLAIM/UNDERCLAIM, accessible labels, keyboard navigation, and reduced-motion support make Halloween visuals carry real verification meaning. |
| **4. Innovation/Idea (20%)** | R2, R4, R6 | Separating the independently verified outcome from claim alignment, and demonstrating Phantom_Success as an evidence-backed overclaim from a controlled fault, is a novel, theme-fitting take on agent reliability. |
| **5. Presentation (20%)** | R6, R8, R11 | A repeatable real-code scenario, a genuine before/after fix proof with a recorded change reference, honest synthetic labeling, a public demo plus offline path, and a recorded Kiro MCP evidence retrieval make the demonstration credible and repeatable for judges. |
