# Implementation Plan: HauntGraph Core

## Overview

This plan converts the approved `requirements.md` (R1–R11) and corrected `design.md` into incremental, dependency-ordered coding tasks. The build is a monolithic Python/FastAPI/Pydantic/SQLite backend plus a React/TypeScript/React Flow frontend, a Python CLI, and a strictly read-only MCP server, targeting the Kiroween 2026 Costume Contest.

**This is a Costume Contest submission, not a backend engineering exercise.** The five official Kiroween dimensions are equally weighted at 20% each — Potential Impact, Technological Implementation (explicitly emphasizing effective, authentic Kiro usage), Design, Innovation/Idea, and Presentation ([Kiroween 2026 official rules](https://kiroween.devpost.com/rules)). Because Design and Presentation together are 40% of the score, **a correct backend WITHOUT a compelling, FUNCTIONAL Halloween interface is NOT a competition-ready fallback.** The functional UI, the Spectral_View, and the Halloween visual design are therefore **on the critical path**, not a post-backend afterthought. The thesis — **Reported Success vs Verified Outcome**, surfaced as an evidence-backed Phantom_Success OVERCLAIM — stays central to every surface.

The spine is one exceptionally polished end-to-end Phantom_Success flow. The **four mandatory pre-implementation corrections** are front-loaded immediately after the foundational schema/models (Tasks 4–5 and 13.2/13.3), before the verdict engine is completed, so the engine is built correct-by-construction. An early end-to-end vertical slice (Task 10) proves the P0 spine, and a **lightweight UI proof-of-concept (Task 10.2) plus a Halloween design-system kickoff (Task 10.3)** prove the competition-facing surface early rather than deferring all visual work to the end. Authentic Kiro usage (steering + hooks) is established **up front (Task 1.4)**, not retrofitted for compliance.

**Priority tags:** `P0` = launch-critical spine (vertical slice, the four corrections, the early UI PoC, the core CLI including the real user-artifact path, authentic Kiro usage up front, and release gates). `P1` = full UI polish, public deploy, MCP demo + Kiro-assisted repair demonstration, full accessibility, submission packaging. `Optional` = Time_Warp scrubber, extra scenarios, Verification_Passport, LLMBackedAgent, bonus blog/social submissions.

**Convention:** sub-tasks marked with `*` after the checkbox are optional/enhancement and are NOT implemented by default.

**Release-blocking priority rule:** ANY task required by a mandatory release GATE remains REQUIRED even if tagged `P1`. The following are **gate-required** regardless of their P0/P1 label and are NOT cuttable: real evidence-backed Spectral UI (16.3), functional Before/After comparison (16.5), read-only MCP + authentic Kiro usage evidence (1.4, 17.1, 17.2), functional judge access (20.5), video + submission (19.3, 20.5), and basic accessibility (18.1). A `P1` label does not make a gate-required task cuttable.

**Integrity note:** Kiro-assisted repair evidence (Task 17.2) must come from REAL development actions and tests — never a fabricated or retrospectively invented repair episode.

---

## Tasks

- [x] 1. Repository, tooling, authentic Kiro usage, and clean-clone bootstrap
  - [x] 1.1 Create backend project skeleton and dependency config
    - Create `backend/` package layout (`hauntgraph/` with `models/`, `store/`, `engine/`, `faultlab/`, `api/`, `cli/`, `mcp/`), `pyproject.toml` pinning Python, FastAPI, Pydantic v2, uvicorn, and a ULID library; add `python-ulid`/equivalent
    - Configure pytest + Hypothesis and a `tests/` tree; add ruff/black config for lint/format
    - Add a real smoke test `test_smoke_imports` that asserts the `hauntgraph` package imports and checks a trivial invariant (e.g. a package version constant or an enum member)
    - **Completion check:** `make install` (or `pip install -e .`) succeeds on a clean clone and `pytest -q` COLLECTS AND PASSES at least one test (`test_smoke_imports`); zero-collection is NOT treated as success
    - **Priority:** P0
    - **Depends on:** (none)
    - _Requirements: R11_
  - [x] 1.2 Create frontend project skeleton and dependency config
    - Scaffold `frontend/` with Vite + React + TypeScript + React Flow + a data-fetching layer (React Query or equivalent); add ESLint/Prettier
    - Add a browser E2E runner config (Playwright) under `frontend/e2e/`
    - **Completion check:** `npm ci && npm run build` produces a production bundle; `npx playwright --version` resolves; a placeholder E2E test file is collected
    - **Priority:** P0
    - **Depends on:** (none)
    - _Requirements: R7, R11_
  - [x] 1.3 Clean-clone setup scripts and Makefile
    - Add a `Makefile`/scripts (`setup`, `test`, `backend-dev`, `frontend-dev`, `e2e`, `demo`) and a top-level README section documenting clean-clone setup with no paid LLM credentials
    - Add an OSS `LICENSE` reference check and ensure root `.kiro/` is committed
    - **Completion check:** `make setup && make test` runs backend + frontend test suites to completion from a fresh clone and reports per-test pass/fail; no paid-LLM network call occurs
    - **Priority:** P0
    - **Depends on:** 1.1, 1.2
    - _Requirements: R10, R11_
  - [x] 1.4 Authentic Kiro steering + hooks up front
    - Create useful `.kiro/steering/` rules BEFORE feature implementation (e.g. engineering conventions, evidence-provenance invariants, clock-domain rule, "no claim ever authors an Observation" rule) so Kiro guides the build from the start
    - Configure Kiro Hooks for targeted automatic tests/validation (e.g. run the backend test subset or lint on save of engine/store files) and preserve EVIDENCE of real hook executions (a committed hook-run log/artifact under `.kiro/`)
    - Start a running `KIRO_USAGE.md` (or similar) recording specific engineering problems caught/corrected via spec-driven development; seed it with the four pre-implementation corrections already found (clock-domain consistency, Fix/Retest API consistency, verdict finality, Git verification guard) and update it as work proceeds
    - **Completion check:** `.kiro/steering/` and `.kiro/hooks/` are committed; at least one hook has a recorded execution artifact committed under `.kiro/`; `KIRO_USAGE.md` exists, is seeded with the four corrections, and is updated as work proceeds
    - **Priority:** P0
    - **Depends on:** 1.1
    - _Requirements: R10_
  - [x] 1.5 Devpost submission draft + deployment target skeleton
    - Create the Devpost submission draft early (title, tagline, category = Costume Contest, five-dimension narrative stubs); reserve the deployment target/account (PaaS) so hosting is not a last-minute blocker
    - Stub judge-testing instructions and a Best Student Project eligibility note (institution, degree/year, student email, LinkedIn placeholders)
    - **Completion check:** a committed `SUBMISSION.md` (or Devpost draft link recorded in-repo) with the category, tagline stub, five-dimension stubs, reserved deployment target, and judge-testing/eligibility stubs
    - **Priority:** P1
    - **Depends on:** 1.1
    - _Requirements: R11_
  - [x] 1.6 Early deployment smoke check
    - Once the minimal backend+frontend scaffold exists, stand up a throwaway/initial deploy (or container build + health check) and verify the app serves a health endpoint and the built frontend — do NOT wait until December 1 for the first deployment attempt. This de-risks hosting early; the full backend-connected hosted live demo stays at Task 19.1 and the full Spectral implementation stays at Task 16
    - **Completion check:** a scripted deploy/health smoke (`make deploy-smoke` or equivalent) returns healthy against a built image/scaffold (health endpoint responds and the built frontend is served)
    - **Priority:** P1
    - **Depends on:** 1.1, 1.2
    - _Requirements: R11_

- [x] 2. Core domain models (Pydantic)
  - [x] 2.1 Contract and condition models
    - Implement `OutcomeContract` (name 1–128, version, 1–100 `ContractCondition`s) and `ContractCondition` (`observable_source`, decidable `predicate`, `observation_window_ms` default 5000, `required`) with typed-ULID id prefixes (`ctr_`, `cnd_`)
    - **Completion check:** `test_contract_models_validate_bounds` passes (rejects 0 conditions, >100 conditions, name length out of range at the model layer)
    - **Priority:** P0
    - **Depends on:** 1.1
    - _Requirements: R1_
  - [x] 2.2 Evidence record models with the observation discriminator and dual-clock fields
    - Implement `ExecutionClaim` (`clm_`), `Observation` (`obs_`) with `observation_type` ∈ {positive, provisional_negative, authoritative_negative, checker_error}, `ToolInvocation` (`tli_`), `VerificationFinding` (`fnd_`, nullable `condition_id`, possibly-empty `observation_ids`), `OutcomeVerdictRecord` (`vdt_`), `ClaimAlignmentRecord` (`aln_`), `RunManifest` (`mft_`), `Fix`, `Retest`, `ImplementationVersion`
    - Each time-bearing record carries LOGICAL `capture_ts`, logical ingestion marker (`ingestion_seq` monotonic + logical `ingestion_ts`), and display-only wall-clock `audit_ts`; `EvidenceClassification` ∈ {Recorded_Fact, Deterministic_Finding, Hypothesis, Unknown}; Observation carries `source` (non-empty), `timestamp_trusted`, `status` ∈ {active, superseded, absent}
    - **Completion check:** `test_evidence_models_fields_present` passes asserting every Observation requires non-empty source, `capture_ts`, `ingestion_seq`, `ingestion_ts`, and exactly one `observation_type` and one classification
    - **Priority:** P0
    - **Depends on:** 2.1
    - _Requirements: R5_

- [x] 3. Evidence_Store SQLite schema and repository layer
  - [x] 3.1 Schema DDL for all distinct record types
    - Create the SQLite schema exactly as designed: `outcome_contract`, `contract_condition`, `execution`, `execution_claim`, `observation` (incl. `observation_type` CHECK, `ingestion_seq`, logical `ingestion_ts`, display-only `audit_ts`, indexes on exec/condition/capture_ts/ingestion_seq), `tool_invocation`, `verification_finding` (nullable `condition_id`), `finding_observation` join, `outcome_verdict` (append-only), `claim_alignment` (append-only), `fix`, `retest`, `run_manifest`
    - Contracts stored strictly separately from observations and claims
    - **Completion check:** `test_schema_creates_and_round_trips` passes storing then reading back each record type with stable typed-ULID ids and distinct tables
    - **Priority:** P0
    - **Depends on:** 2.2
    - _Requirements: R1, R5_
  - [x] 3.2 Repository with monotonic ingestion marker and insert-only manifest
    - Implement repository CRUD-read + insert; assign `ingestion_seq` via a per-store monotonic counter and logical `ingestion_ts` from the Virtual_Clock at write; expose NO update path for `run_manifest` (insert-only)
    - Implement stable-id generation (type-prefixed ULID) assigned on insert, never changed
    - **Completion check:** `test_ingestion_seq_monotonic` and `test_manifest_insert_only` pass (ids never change; no code path mutates a stored manifest)
    - **Priority:** P0
    - **Depends on:** 3.1
    - _Requirements: R5_
  - [x] 3.3 Superseded/absent retention and evidence-gap findings
    - Implement retaining superseded/absent Observations (status flag, never deleted) and evidence-gap `VerificationFinding`s that reference zero Observations plus the unmet Contract_Condition id; enforce exactly one `EvidenceClassification`; reject timestamp-less imported Observations with a recorded Finding
    - **Acceptance criterion (verification contract 7c):** a superseded Observation is RETAINED (status flag only), and a re-evaluation performed as-of an EARLIER `(evaluation_time, seq_cutoff)` still reflects exactly what was admissible then — superseding later evidence never rewrites an earlier historical as-of result
    - **Completion check:** `test_superseded_reference_retained`, `test_evidence_gap_finding_zero_obs`, `test_timestampless_import_rejected`, and `test_superseded_preserves_historical_asof` pass
    - **Priority:** P0
    - **Depends on:** 3.2
    - _Requirements: R5, R3_

- [x] 4. Correction #1 — Clock-domain consistency (Virtual_Clock + as-of visibility)
  - [x] 4.1 Virtual_Clock abstraction with three backings
    - Implement the `VirtualClock` protocol (`now`, `advance`, `window_expiry`); provide a test/demo advancing clock, a real-time (wall-clock) backing, and an accelerated-laboratory backing that advances logical time rather than sleeping
    - **Completion check:** `test_virtual_clock_backings` passes (advance drives expiry without real elapsed time; real-time backing reflects wall-clock; accelerated backing advances logical time)
    - **Priority:** P0
    - **Depends on:** 2.2
    - _Requirements: R3, R6, R11_
  - [x] 4.2 As-of admissibility using the LOGICAL ingestion marker only
    - Implement `admissible(o, cond, now, seq_cutoff)`: `capture_ts <= now` (logical), `ingestion_seq <= seq_cutoff`, relevant `condition_id`, `status == active`, `timestamp_trusted`; wall-clock `audit_ts` is NEVER consulted in any verdict comparison
    - **Completion check:** `test_asof_admissible_logical_only` passes; a dedicated `test_engine_never_compares_clock_domains` asserts no satisfaction/visibility comparison reads `audit_ts`, and as-of filtering yields identical results under the real-time and accelerated clocks
    - **Priority:** P0
    - **Depends on:** 4.1, 3.2
    - _Requirements: R3, R6, R11_

- [x] 5. Correction #3 — Verdict finality: immutable append-only history + current selection
  - [x] 5.1 Append-only verdict/alignment history writer
    - Implement appending one immutable `outcome_verdict` row (and derived `claim_alignment` row) per evaluation, stamped with logical `evaluation_time` and `seq_cutoff`; no update/delete path
    - **Acceptance criterion (verification contract 7c support):** the independent checker's Observation `source` is set by the CHECKER, never by the agent/claim; the writer records the checker-authored source verbatim and no claim-side input can set an Observation source
    - **Completion check:** `test_verdict_history_append_only` passes asserting a prior row is byte-for-byte unchanged after a new evaluation; `test_claim_cannot_author_independent_observation` passes (a self-declared source string from the claim side is never accepted as an Observation source)
    - **Priority:** P0
    - **Depends on:** 3.2, 4.1
    - _Requirements: R3, R5_
  - [x] 5.2 Deterministic current-verdict selection
    - Implement current-verdict selection: greatest logical `evaluation_time`, tie-broken by greatest `seq_cutoff`, then greatest row ULID; return `{current, history}`
    - **Completion check:** `test_current_verdict_selection_and_immutable_history` passes (a late in-window reassessment appends a new VERIFIED row over an earlier INCONCLUSIVE row; the earlier row is unchanged; current = appended row)
    - **Priority:** P0
    - **Depends on:** 5.1
    - _Requirements: R3_

- [x] 6. Verdict engine Stage 1 — per-condition evaluation
  - [x] 6.1 Observation partitioning and core branches on observation_type
    - Implement `evaluate_condition` branching on `observation_type` (never on `Finding.kind`): absent/unobservable source → Unknown (PENDING open / INCONCLUSIVE expired); checker_error → INCONCLUSIVE + Finding; positives filtered to `capture_ts <= window_expiry`; authoritative negatives collected; provisional negatives not decisive
    - **Completion check:** unit tests for edge cases (c) checker_error → INCONCLUSIVE, (d) claim-only → PENDING/INCONCLUSIVE, (e) late-capture positive not counted pass
    - **Priority:** P0
    - **Depends on:** 4.2, 5.1
    - _Requirements: R2, R3_
  - [x] 6.2 is_irreconcilable() — temporal change vs same-snapshot conflict
    - Implement `is_irreconcilable(p, n, cond)` keyed on trusted timestamps + `same_source_of_truth` + `same_logical_snapshot`; same-snapshot clash → INCONCLUSIVE + conflict Finding; different-logical-time transition resolved by window contract
    - **Completion check:** unit tests (b) same-snapshot positive+authoritative_negative → INCONCLUSIVE and (b2) earlier absent then later in-window positive at a different logical time → SATISFIED pass
    - **Priority:** P0
    - **Depends on:** 6.1
    - _Requirements: R3_
  - [x] 6.3 Flagship provisional/authoritative negative + delayed consistency
    - Implement delayed consistency: provisional_negative followed by in-window positive → SATISFIED (not conflict); authoritative_negative with no valid positive → VIOLATION; absence after expiry → INCONCLUSIVE; failure-to-observe never a verified-negative
    - **Completion check:** unit test (a) provisional then valid positive → SATISFIED, plus VIOLATION-only-on-authoritative-negative and INCONCLUSIVE-after-expiry tests pass; the full per-condition decision table is exercised
    - **Priority:** P0
    - **Depends on:** 6.2
    - _Requirements: R2, R3, R6_
  - [x] 6.4 Server-controlled identity contract for conflict and fix evidence
    - Narrowly scoped acceptance contract (NOT a general observability platform): (a) `same_source_of_truth()` and `same_logical_snapshot()` used by `is_irreconcilable()` derive snapshot/source identity from SERVER-CONTROLLED evidence (e.g. the run-scoped report DB identity + a server-stamped snapshot/version token), never from a free-text client string; (d) source digests and Git before→after relationships are computed/confirmed from actual SERVER-CONTROLLED executable/source evidence, reinforcing the Correction #4 guard in Task 13.2
    - **Completion check:** `test_is_irreconcilable_snapshot_identity_server_controlled` passes (a client-supplied identity string cannot force or suppress a same-snapshot conflict; only server-controlled identity drives it) and it is asserted to feed the same guard reinforced by `test_identical_source_digest_never_verified_git` (Task 13.2)
    - **Priority:** P0
    - **Depends on:** 6.2
    - _Requirements: R2, R3_

- [x] 7. Verdict engine Stage 2 — aggregation, and Claim_Alignment
  - [x] 7.1 Aggregation precedence
    - Implement `aggregate` over required conditions with precedence VIOLATION > INCONCLUSIVE > PENDING > VERIFIED; a satisfied condition with an open window still yields VERIFIED
    - **Completion check:** `test_aggregation_precedence` passes reproducing all worked examples (VIOLATION+INCONCLUSIVE→VIOLATION; INCONCLUSIVE+PENDING→INCONCLUSIVE; PENDING+rest SATISFIED→PENDING; all SATISFIED w/ open window→VERIFIED)
    - **Priority:** P0
    - **Depends on:** 6.3
    - _Requirements: R3_
  - [x] 7.2 Claim_Alignment derivation (after and independent of verdict)
    - Implement alignment table: success+VERIFIED→MATCH, failure+VIOLATION→MATCH, success+VIOLATION→OVERCLAIM (record Phantom_Success), failure+VERIFIED→UNDERCLAIM; PENDING/INCONCLUSIVE or none/unrecognized/non-terminal/conflicting-terminal → NOT_ASSESSABLE (record conflicting-claims Finding, never fabricate)
    - **Completion check:** `test_claim_alignment_table` passes for every pair; `test_verdict_independent_of_claim` asserts changing/removing claim evidence never changes the Outcome_Verdict
    - **Priority:** P0
    - **Depends on:** 7.1
    - _Requirements: R4_

- [x] 8. Contract validation and binding (engine-facing)
  - [x] 8.1 Contract submission validation
    - Validate on submit: reject empty (zero conditions) leaving store unchanged with "at least one Contract_Condition required"; reject non-measurable condition identifying it; store separately from observations/claims
    - **Completion check:** `test_reject_empty_contract` and `test_reject_non_measurable_condition` pass and assert the store is unchanged
    - **Priority:** P0
    - **Depends on:** 3.1, 2.1
    - _Requirements: R1_
  - [x] 8.2 Exactly-one-version binding and unknown/unobservable source handling
    - Reject evaluation unless exactly one contract version is bound; record conditions referencing absent/unobservable sources as Unknown (never satisfied)
    - **Completion check:** `test_reject_ambiguous_version_binding` and `test_absent_source_is_unknown` pass
    - **Priority:** P0
    - **Depends on:** 8.1, 6.1
    - _Requirements: R1_

- [x] 9. Fault Lab and Phantom_Success scenario
  - [x] 9.1 Per-run isolated report DB and ToolCallingAgent abstraction
    - Implement run-scoped temp SQLite report DB at `{temp}/hauntgraph/reports/{run_uuid}.sqlite3`, created at run start, recorded in `RunManifest.report_db_identity`, removed after evidence capture; define `ToolCallingAgent` interface and `SimulatedAgent`
    - **Completion check:** `test_per_run_db_isolation` passes (no reads/writes to any shared/production store; each run gets a distinct `run_uuid` file)
    - **Priority:** P0
    - **Depends on:** 3.2, 4.1
    - _Requirements: R6_
  - [x] 9.2 Seeded transient-fault tool execution with ToolInvocation records
    - Implement the persistence tool with an explicit `BEGIN…COMMIT`, a seeded transient first-write fault forcing ROLLBACK, and one `ToolInvocation` per attempt (outcome committed|failed|rolled_back); fault toggle off produces the non-faulty outcome
    - **Completion check:** `test_seeded_fault_deterministic` passes (same seed → identical fault effects, claim status, condition results across repeated runs); `test_fault_toggle_off` passes
    - **Priority:** P0
    - **Depends on:** 9.1
    - _Requirements: R6_
  - [x] 9.3 Independent committed-read checker (separate connection)
    - Implement the independent checker that opens its OWN connection, reads committed state only, and emits an Observation (`source=independent`): absent before deadline → provisional_negative; present ≤ deadline → positive; still absent at deadline → authoritative_negative. The checker never receives the tool return value
    - **Acceptance criterion (verification contract 7b):** the independent checker SETS the Observation `source` itself; a self-declared source string from the agent/claim is NEVER sufficient to authorize or label an independent Observation (enforced here and asserted by `test_claim_cannot_author_independent_observation` in Task 5.1)
    - **Completion check:** `test_cross_connection_committed_read` passes covering rollback→absent, retry-within-window→present, deadline-absent→authoritative_negative under both test and accelerated clocks; checker-authored source is asserted
    - **Priority:** P0
    - **Depends on:** 9.2, 4.2
    - _Requirements: R2, R6_
  - [x] 9.4 Buggy and corrected implementations + fixture tagging + real-executed-code
    - Buggy impl swallows the fault and reports success with no committed row; corrected impl adds bounded retry (max attempts, Virtual_Clock delay) + independent verification, reporting success only when conditions satisfied; tag every scenario record `is_fixture=1`; derive all records from executed code
    - **Completion check:** `test_buggy_scenario_overclaim` (VIOLATION/OVERCLAIM) and `test_corrected_scenario_verified` pass; `test_records_from_executed_code_not_static_json` and `test_fixture_tagging` pass; truthful failure for an unresolved fault is never VERIFIED
    - **Priority:** P0
    - **Depends on:** 9.3, 7.2
    - _Requirements: R6_

- [x] 10. EARLY END-TO-END PHANTOM SUCCESS VERTICAL SLICE (P0 spine) + competition-facing UI PoC
  - [x] 10.1 Minimal in-process slice wiring
    - Wire a single code path: declare one SQLite-backed contract → run buggy Phantom_Success scenario → record claim + ToolInvocations + independent Observations + manifest → evaluate engine → VIOLATION + OVERCLAIM → retrieve stored evidence and verdict
    - **Completion check:** `test_phantom_success_vertical_slice` integration test passes end-to-end asserting VIOLATION, OVERCLAIM, a Finding referencing the Observation + unmet condition, and all evidence retrievable by stable id
    - **Priority:** P0
    - **Depends on:** 9.4, 8.2, 5.2
    - _Requirements: R1, R2, R3, R4, R5, R6_
  - [x] 10.2 Lightweight UI proof-of-concept
    - Build a minimal but visually distinct web view (may precede the full React Flow build in Task 16) that CONSUMES the Task 10.3 design tokens/metaphor map and shows the agent-reported SUCCESS, the independently computed VIOLATION, a visually DISTINCT Spectral reveal of the OVERCLAIM (using the 10.3 metaphor→verification-state bindings, not retrofitted styling), and inspection of the actual backing evidence produced by Task 10.1 (claim, Observation, unmet condition) — every visible element resolves to a real stored evidence id
    - This proves the competition-facing surface early so Design/Presentation are not backend-gated; because it depends on 10.3, the design tokens exist before the PoC is styled
    - **Completion check:** an E2E or scripted UI check renders success-vs-violation side by side and a DISTINCT spectral reveal built from the 10.3 tokens/metaphor map, each backed by real stored evidence ids from the vertical slice
    - **Priority:** P0
    - **Depends on:** 10.1, 1.2, 10.3
    - _Requirements: R7_
  - [x] 10.3 Halloween visual design-system kickoff
    - Establish the visual language/tokens EARLY (before the UI PoC): dark muted palette with verdict-severity accents, humanist sans + monospace for identifiers, the metaphor→verification-state binding rules, and a reduced-motion plan — committed as a design-tokens/style module the UI PoC (10.2) and the later full build consume
    - **Completion check:** a committed design-tokens/style module plus a documented metaphor→verification-state map (phantom overlay, haunting intensity, flicker for rolled-back ToolInvocation, seance pulse for provisional reads, fog for NOT_ASSESSABLE) that Tasks 10.2, 16.3 and 20.3 build on
    - **Priority:** P1
    - **Depends on:** 10.1
    - _Requirements: R7_

- [x] 11. Property-based and concurrency/edge test suite (high-value subset)
  - [x] 11.1 Property-based tests for verdict/claim core
    - Hypothesis tests (≥100 iterations, tagged `Feature: hauntgraph-core, Property {n}`) for Properties 5, 6, 8, 10 (verdict⟂claim independence), 11 (conflict), 12 (precedence), 13 (checker error), 14/15 (window boundary + untrusted timestamp), 16 (provisional/terminal), 9/17 (alignment table), 18–21 (provenance), 1 (round-trip), 24 (determinism), 34 (redaction)
    - Property 24 (determinism) requires executing the real deterministic Fault Lab scenario from Task 9.4; NO scenario-dependent property test may run before the scenario (9.4) exists
    - **Completion check:** all listed property tests pass at ≥100 iterations; generators exercise boundary capture_ts, mixed observation_type sets, same-snapshot vs different-time pairs, future-dated and not-yet-ingested observations
    - **Priority:** P0
    - **Depends on:** 7.2, 3.3, 9.4
    - _Requirements: R2, R3, R4, R5_
  - [x] 11.2 Concurrency/edge example tests
    - Tests for Virtual_Clock window expiry, cross-connection SQLite visibility, late/untrusted timestamps, intra-condition conflict, checker error, and as-of reassessment of late-ingested in-window evidence
    - **Completion check:** `test_asof_reassessment_in_window_late_ingest` passes (earlier row preserved; reassessment appends a counting row); `test_late_capture_never_counts` passes
    - **Priority:** P0
    - **Depends on:** 10.1
    - _Requirements: R3, R6_

- [x] 12. FastAPI REST API
  - [x] 12.1 Contracts and scenario-run endpoints
    - Implement `POST /contracts` (validation 400s), `GET /contracts/{id}`, `GET /contracts?name=`, `POST /scenarios/{name}/run` (impl buggy|corrected, fault on|off, seed → NEW run identity), `GET /executions/{id}` (409 if isolated env unavailable)
    - **Completion check:** API contract tests assert 400 empty/non-measurable, 404 missing, each run creates a distinct `run_uuid`
    - **Priority:** P0
    - **Depends on:** 10.1
    - _Requirements: R1, R6_
  - [x] 12.2 Evidence/verdict/graph/events endpoints
    - Implement `GET /executions/{id}/evidence` (claims, observations, tool_invocations, findings), `/manifest`, `/verdict` returning `{current, history}`, `/graph` (nodes incl. ToolInvocation, labeled edges, each mapping to a stored record), `/events` (capture_ts asc)
    - **Completion check:** `test_verdict_endpoint_current_and_history` passes; graph nodes/edges each resolve to a stored record id
    - **Priority:** P0
    - **Depends on:** 12.1, 5.2
    - _Requirements: R7, R8_

- [x] 13. Correction #2 + #4 — Fix & Retest (manifest equivalence + Git verification guard)
  - [x] 13.1 Manifest-based equivalence check
    - Implement `check_equivalence` reading two RunManifests, comparing task_identity, contract_id, contract_version, logical_input_digest, fault_config_digest, fault_seed (excluding implementation/source digests), returning per-field matches; fix canonicalization + hash method for the digests
    - **Completion check:** `test_equivalence_only_impl_may_differ` passes (equivalent iff only Implementation_Version/source differs)
    - **Priority:** P0
    - **Depends on:** 9.1, 3.2
    - _Requirements: R8_
  - [x] 13.2 Git verification guard (Correction #4)
    - Implement `verify_fix_evidence`: `verified_git` requires BOTH `before.source_digest != after.source_digest` AND a server-confirmed Git before→after relationship; identical digests short-circuit to `unverified` (`reexecution_no_new_fix`) regardless of any client label/SHA. Source digests and Git relationships are computed/confirmed from actual SERVER-CONTROLLED source evidence (reinforced by Task 6.4 contract (d))
    - **Completion check:** `test_identical_source_digest_never_verified_git` passes; a resolvable-commit case yields `verified_git` and an unresolvable/label-only case yields `unverified`
    - **Priority:** P0
    - **Depends on:** 13.1
    - _Requirements: R8_
  - [x] 13.3 `/fix-retest` endpoint response matrix (Correction #2)
    - Implement `POST /fix-retest` (two execution ids, optional claimed ref, `prove_fix` default false) and `GET /fix-retest/{id}`; always return `fix_evidence_status`, `fix_case`, `equivalence_ok`, `proof_requested_but_unverified`; plain comparison of two committed impls → **200 unverified** with correct `fix_case`; errors reserved to 404 unknown id, 400 malformed, 409 not equivalent; `prove_fix=true` with failed guard → **200** + `proof_requested_but_unverified=true`
    - **Completion check:** `test_plain_comparison_without_git_is_200_unverified`, `test_fixretest_404_400_409_matrix`, and `test_prove_fix_failed_guard_is_200_flagged` pass; Retest VERIFIED gate (start+end+≥1 observation+all required satisfied, else INCONCLUSIVE) and reset-state isolation covered
    - **Priority:** P0
    - **Depends on:** 13.2, 12.2
    - _Requirements: R8_
  - [x] 13.4 Record genuine `execution.end_ts` at run completion
    - Capture the ACTUAL logical execution completion time as `execution.end_ts` when the run completes (the scenario/agent run has finished, before or independently of any verdict evaluation); handle successful, failed and deadline-expired executions; preserve `start_ts <= end_ts` ordering; NEVER substitute the independent evaluation/checker time for completion; preserve append-only evidence (no rewriting of previously stored rows other than the single completion write of a still-open execution)
    - **Completion check:** a test asserts `end_ts` is set from run completion for successful, failed and deadline-expired executions with `start_ts <= end_ts`, that it never equals an independently later evaluation time by construction, and that Fix/Retest (13.3) cannot mistake an incomplete execution (no genuine `end_ts`) for a completed one; evidence rows stay append-only
    - **Priority:** P1
    - **Depends on:** 13.3, 10.1
    - _Requirements: R8_

- [x] 14. Developer CLI
  - [x] 14.1 Sample evaluation command
    - Implement CLI evaluating a supported sample Execution against a contract, printing Outcome_Verdict + Claim_Alignment + Findings + referenced evidence ids; zero exit on success; non-zero exit + error for unsupported Execution or missing contract (no verdict emitted)
    - **Completion check:** `test_cli_phantom_success_violation_overclaim` passes (VIOLATION/OVERCLAIM, exit 0); `test_cli_bad_input_nonzero_exit` passes; `test_cli_engine_agreement` asserts identical verdict to the engine
    - **Priority:** P0
    - **Depends on:** 10.1
    - _Requirements: R9_
  - [x] 14.2 Core user-provided local-artifact verification
    - CORE capability: the product MUST be usable on at least ONE developer-provided artifact. Implement verifying one local JSON artifact against a simple DECLARED local contract (existence / JSON validity / schema / required-field checks) using the SAME core verdict engine — no arbitrary code execution, no production credentials, resolution confined to an allowed local scope with a bounded payload. If no Execution_Claim is supplied → Claim_Alignment NOT_ASSESSABLE while the Outcome_Verdict is still computed. The capability toggle never alters the sample path. (Advanced framework/agent integrations remain Optional, Task 21.4.)
    - **Completion check:** `test_cli_artifact_safe_rejections` (missing file, oversized payload, out-of-scope path → non-zero exit, no read), `test_cli_no_claim_not_assessable`, `test_cli_capability_toggle_no_effect_on_sample`, AND `test_cli_real_user_json_artifact_verified` (a genuine user JSON artifact evaluated against a declared local contract produces a verdict) all pass
    - **Priority:** P0
    - **Depends on:** 14.1
    - _Requirements: R9_

- [x] 15. Security and privacy
  - [x] 15.1 Allowlist-first persistence + pattern redaction
    - Implement per-Observation-type field allowlist (drop non-allowlisted before write) and sensitive-pattern redaction placeholder on allowlisted fields; no plaintext secrets stored; enumerate the allowlist and sensitive-pattern set
    - **Completion check:** `test_allowlist_and_redaction` passes asserting non-allowlisted fields absent and matched secrets replaced before storage
    - **Priority:** P0
    - **Depends on:** 3.2
    - _Requirements: R11_
  - [x] 15.2 Public-demo sandbox bounds and request rejection
    - Enforce fixed-scenario-set-only input; reject/bound arbitrary paths, arbitrary code, unbounded runtime, unrestricted fault injection; per-run temp DB + process resource limits; per-run runtime (~3s wall-clock via accelerated clock), concurrency pool, per-IP rate limit, storage cap (200 executions, 503 `demo_storage_full`, no eviction; operator-only offline reset)
    - **Completion check:** `test_public_demo_rejects_unsafe_requests` passes for each unsafe input class; bounded-run script stays within caps
    - **Priority:** P1
    - **Depends on:** 9.1, 12.1
    - _Requirements: R11_

- [x] 16. Frontend investigation interface (full React Flow build)
  - [x] 16.1 Typed API client and data layer
    - Implement a typed API client and React Query caching for `/executions/{id}` sub-resources; graph derived from `/graph`; evolve the Task 10.2 PoC into the full data layer
    - **Completion check:** `test_api_client_types` (TS build) passes and a smoke render fetches an execution
    - **Priority:** P0
    - **Depends on:** 12.2, 10.2
    - _Requirements: R7_
  - [x] 16.2 Comparison panels + evidence graph (React Flow)
    - Render Reported_State vs Verified_Outcome in two labeled panels; render the execution+evidence graph with distinct nodes (Execution, Claim, Observation, ToolInvocation, Finding) and labeled edges, every node/edge mapping to a stored record; empty-state and PENDING-open-window states handled
    - **Completion check:** E2E `comparison_and_graph.spec` asserts two labeled panels, ToolInvocation nodes present, empty-state message, PENDING not shown as passed/failed
    - **Priority:** P0
    - **Depends on:** 16.1
    - _Requirements: R7_
  - [x] 16.3 Functional Spectral_View — three presentations
    - Implement Spectral_View deriving from stored verdict + alignment + relationships, consuming the Task 10.3 design tokens/metaphor map: OVERCLAIM/UNDERCLAIM evidence-backed mismatch (inspectable conditions/observations/nodes/edges/findings), MATCH "no verified mismatch", NOT_ASSESSABLE "insufficient or pending verification"; never convey state by color/label alone
    - **Completion check:** E2E `spectral_three_presentations.spec` asserts the three distinct presentations and that backing records are revealed
    - **Priority:** P0
    - **Depends on:** 16.2, 10.3
    - _Requirements: R7_
  - [x] 16.4 Evidence inspection panel + Capture_Timestamp timeline
    - Selecting a Finding shows referenced Observations + Contract_Conditions with adjacent Evidence_Classification labels; render the launch-critical timeline ordered by capture_ts asc with ULID tie-break; late/untrusted events shown but flagged and never reordered
    - **Completion check:** E2E `inspection_and_timeline.spec` asserts classification labels adjacent and ascending capture_ts ordering
    - **Priority:** P0
    - **Depends on:** 16.2
    - _Requirements: R7_
  - [x] 16.5 Before/After comparison UI with honest fix-evidence labeling
    - Render before/after verdicts with manifest equivalence result and the four fix cases; show `verified_git` vs `unverified` honestly; LIVE vs RECORDED badge; accelerated "laboratory time, accelerated" indicator on accelerated live runs
    - **Completion check:** E2E `fix_retest_labeling.spec` asserts verified_git shown only for case 1, unverified comparisons labeled as comparison/historical/rerun, and live/recorded + laboratory-time badges present
    - **Priority:** P1
    - **Depends on:** 16.2, 13.3
    - _Requirements: R8_

- [x] 17. Read-only Kiro MCP server + Kiro-assisted demonstration
  - [x] 17.1 Read-only MCP tools over the Evidence_Store
    - Implement `list_executions`, `get_execution_evidence`, `get_verdict` ({current, history}), `get_findings`, `get_fix_retest_comparison`; explicit empty result for unknown ids; returned ids match stored ids; no write-capable tool exists
    - **Completion check:** `test_mcp_readonly_no_mutation` passes (any attempted mutation rejected, store unchanged), `test_mcp_unknown_id_empty`, and `test_mcp_identifier_match` pass
    - **Priority:** P1
    - **Depends on:** 12.2
    - _Requirements: R10_
  - [x] 17.2 Read-only MCP evidence retrieval + Kiro-assisted repair demonstration
    - AFTER the backend exists, demonstrate Kiro genuinely querying execution evidence via the read-only MCP server (Phantom_Success evidence + verdict with matching stable identifiers); then document a Kiro-ASSISTED investigation and source fix tied to the Fix/Retest flow (Task 13.3) with ACTUAL test evidence — i.e. a recorded before VIOLATION, a Kiro-assisted corrected implementation, and an after VERIFIED retest. Append the episode to `KIRO_USAGE.md`
    - **Completion check:** a recorded MCP retrieval shows matching stable identifiers; `KIRO_USAGE.md` records the Kiro-assisted repair with the before/after execution ids and the passing retest evidence; the `.kiro/` steering/hooks committed earlier (Task 1.4) are referenced
    - **Priority:** P1
    - **Depends on:** 17.1, 13.3
    - _Requirements: R10_

- [x] 18. Accessibility and browser E2E release coverage
  - [x] 18.1 Accessibility: labels, keyboard nav, reduced motion
    - Add text labels for interactive elements; keyboard navigation to select Executions, Findings, and graph nodes; reduced-motion handling that preserves conveyed meaning; color paired with text + shape
    - **Completion check:** E2E `accessibility_smoke.spec` asserts labels, keyboard selection of the three target types, and reduced-motion behavior; supplemented by a documented manual pass
    - **Priority:** P1
    - **Depends on:** 16.3, 16.4
    - _Requirements: R7_
  - [x] 18.2 Three-minute demo arc E2E
    - E2E covering Reported Success → Contradictory Verified Outcome → Spectral investigation → inspectable proof → Fix & Retest VIOLATION→VERIFIED → MCP retrieval
    - **Completion check:** `three_minute_arc.spec` passes end-to-end in a browser run
    - **Priority:** P0
    - **Depends on:** 16.5, 17.1
    - _Requirements: R7, R10_

- [ ] 19. Bounded live public demonstration + recorded replay
  - [ ] 19.1 Hosted bounded live scenario execution
    - Deploy a container (PaaS, using the target reserved in Task 1.5) running the FastAPI backend + frontend executing FRESH fixed Phantom_Success runs (new run identity, per-run temp DB) under bounded runtime/concurrency/rate/storage; accelerated Virtual_Clock reaches a terminal verdict within ~3s wall-clock. Begin an INITIAL hosted deploy here rather than bundling all deployment into final polish
    - **Completion check:** a deployed URL executes a live run producing a live verdict within the bounded budget; resource caps enforced
    - **Priority:** P1
    - **Depends on:** 15.2, 18.2
    - _Requirements: R11_
  - [ ] 19.2 Recorded-incident browse/replay clearly labeled
    - Implement browsing/replaying recorded Executions with a distinct RECORDED badge and an execution-origin field so replay is never presented as live; replay of recorded runs legitimately needs the running app, so this remains dependent on 19.1. A video or replay is NEVER an adequate substitute for a working application
    - **Completion check:** E2E asserts LIVE vs RECORDED labeling in UI and API
    - **Priority:** P1
    - **Depends on:** 19.1
    - _Requirements: R11_
  - [ ] 19.3 Local-build demonstration video production
    - Produce the three-minute demo VIDEO from a FUNCTIONING LOCAL build (via `make demo`/local build passing the local three-minute-arc E2E), NOT from the hosted deploy, so a hosting failure can never delete the video. This is independently producible from Task 18.2's local arc and does not depend on hosting (19.1). A video is NEVER misrepresented as a functioning application
    - **Completion check:** a recorded YouTube-ready three-minute video captured from a local `make demo`/local build passing the three-minute arc, uploadable even if the hosted deploy fails
    - **Priority:** P1
    - **Depends on:** 18.2
    - _Requirements: R11_

- [ ] 20. Release gates, clean-clone reproducibility, and submission
  - [x] 20.1 Determinism and no-paid-LLM gates in CI
    - CI asserts two clean-clone runs of the same Scenario + contract produce identical Outcome_Verdict values, and the core demonstration path completes with no call to a paid LLM endpoint
    - **Completion check (RELEASE GATE):** `determinism_gate` and `no_paid_llm_gate` pass in CI and block release
    - **Priority:** P0
    - **Depends on:** 11.1, 10.1
    - _Requirements: R11_
  - [-] 20.2 Clean-clone reproduction and 3-minute E2E gates in CI
    - CI runs the documented clean-clone setup to a returned verdict and the full three-minute arc E2E as blocking gates
    - **Completion check (RELEASE GATE):** `clean_clone_repro_gate` and `three_minute_arc_gate` pass in CI
    - **Priority:** P0
    - **Depends on:** 1.3, 18.2
    - _Requirements: R11_
  - [x] 20.3 Visual polish pass (Design dimension)
    - Apply the full Visual Design Specification on top of the Task 10.3 design system: dark muted base, verdict-severity accent palette, humanist sans + monospace for identifiers, metaphor-bound visuals (phantom overlay, haunting intensity, flicker for rolled-back ToolInvocation, seance pulse for provisional reads); enforce the anti-pattern guard
    - **Completion check:** a design review checklist confirms every Halloween element binds to a real verification state and changes with it; removing the theme leaves verification meaning fully present
    - **Priority:** P1
    - **Depends on:** 16.3, 16.4, 10.3
    - _Requirements: R7_
  - [ ] 20.4 Deployment reliability hardening + availability through judging
    - Add process timeouts, health checks, cold-start mitigation, operator-only offline reset procedure (no eviction job, no public destructive endpoint), and per-run temp DB cleanup; document the offline clean-clone fallback path; add an explicit plan to keep the public app freely accessible THROUGH the judging period ending January 29, 2027
    - **Completion check:** a soak script issues bounded concurrent runs without exceeding caps or leaking temp DB files; health endpoint green; a committed availability plan covers the app's uptime through Jan 29, 2027
    - **Priority:** P1
    - **Depends on:** 19.1
    - _Requirements: R11_
  - [ ] 20.5 Submission checklist and finalization
    - Finalize the Devpost submission (from the Task 1.5 draft) using the independently-produced local-build video (Task 19.3), including: judge testing instructions, public YouTube video (from 19.3), GitHub OSS license, committed root `.kiro/` (steering, hooks, specs), clean-clone setup path, and Best Student Project eligibility info (institution, degree/year, student email, LinkedIn); confirm synthetic/laboratory results are visibly labeled everywhere
    - **Submission satisfiability note:** submission is satisfiable with EITHER a valid judge-accessible working application OR a local test build + the local-build video (19.3) when hosting slips; the hosted live demo (19.1) remains the PRIMARY target; a video/replay is NEVER misrepresented as a functioning application
    - **Differentiation acceptance check:** the final demo/README communicates HauntGraph's differentiators WITHOUT claiming outcome verification was invented here, and ACKNOWLEDGES that outcome contracts, deterministic agent verification, evidence citations, timeline inspection, and imported runs already exist in prior products (name the category, e.g. "products such as StateProof"). The five stated differentiators are: (1) actual controlled FAILURE EXECUTION; (2) interactive SPECTRAL investigation of the evidence; (3) reproducible FAULT INJECTION; (4) equivalent BEFORE/AFTER execution comparison; (5) a genuine Kiro-ASSISTED repair+retest development demonstration. The tagline is checked to NOT closely resemble existing-product taglines
    - **Completion check:** submission checklist complete; public demo URL (or local-build path when hosting slips) + MCP retrieval demo + public YouTube video (from 19.3) all linked; README/demo script contains the prior-art acknowledgement + the five differentiators + a non-colliding tagline; `test_synthetic_labeling` passes
    - **Priority:** P0
    - **Depends on:** 20.2, 17.2, 19.3
    - _Requirements: R10, R11_

- [ ] 21. Optional enhancements (post-slice)
  - [ ]* 21.1 Time_Warp verdict-history scrubber
    - Advanced replay scrubbing PENDING→terminal transitions over the append-only history
    - **Completion check:** scrubber replays recorded verdict history without data-model changes
    - **Priority:** Optional
    - **Depends on:** 16.4
    - _Requirements: R7_
  - [ ]* 21.2 Verification_Passport export
    - Exportable summary of contract, evidence, Outcome_Verdict, Claim_Alignment
    - **Completion check:** exported passport round-trips referenced stored ids
    - **Priority:** Optional
    - **Depends on:** 12.2
    - _Requirements: R5, R8_
  - [ ]* 21.3 Additional failure scenarios beyond Phantom_Success
    - **Completion check:** new scenario produces a deterministic recorded verdict under isolation
    - **Priority:** Optional
    - **Depends on:** 9.4
    - _Requirements: R6_
  - [ ]* 21.4 LLMBackedAgent implementation
    - Slot a real-model agent into the `ToolCallingAgent` interface; never on the core demo path
    - **Completion check:** agent conforms to the interface; verdict logic unchanged; excluded from no-paid-LLM gate path
    - **Priority:** Optional
    - **Depends on:** 9.1
    - _Requirements: R6_
  - [ ]* 21.5 Bonus Kiroween blog submission
    - Write an optional blog post describing the HauntGraph build and the Kiro-assisted engineering story for the bonus submission track
    - **Completion check:** published blog post linked from the submission; not required for core eligibility
    - **Priority:** Optional
    - **Depends on:** 20.5
    - _Requirements: R10, R11_
  - [ ]* 21.6 Bonus social submission
    - Optional social post for the bonus submission track
    - **Completion check:** published social post linked from the submission; not required for core eligibility
    - **Priority:** Optional
    - **Depends on:** 20.5
    - _Requirements: R11_

---

## Dependency validation results

A programmatic DAG validation was run against the leaf sub-task graph after applying the execution-readiness patch (added 1.6 and 19.3; changed edges 11.1→9.4, 10.2→10.3, 10.3→10.1, 20.5→19.3; removed 20.5→19.2; removed the fallback-video scope from 19.2):

- **64 leaf tasks** in the graph.
- **All dependency targets exist** — every id in a `Depends on:` line resolves to a real leaf sub-task.
- **Graph is acyclic** — all 64 leaf sub-tasks topologically sort (64/64) with no cycle.
- **Zero wave-order violations** — every prerequisite's wave is strictly lower than its dependent's wave.
- **21.5/21.6 → 20.5 RESOLVED** — 20.5 is in wave 20 and 21.5/21.6 are in wave 21 (strictly later).
- **11.1 → 9.4 RESOLVED** — 9.4 is in wave 11 and 11.1 is in wave 12 (scenario exists before the scenario-dependent property test runs).
- **Video/submission decoupled from hosting** — 19.3 (local-build video) depends on 18.2 (wave 18), not on 19.1; 20.5 depends on 19.3 (not on the hosting-only 19.2). No mandatory task depends on a cut optional task, and video (19.3) + submission (20.5) remain independently executable when hosting (19.1/19.2) slips.
- **Design-before-PoC** — 10.3 (design tokens) is in wave 13 and 10.2 (UI PoC consuming the tokens) is in wave 14 (strictly later).
- **New-task placement:** 1.6 joins wave 1 (depends only on 1.1, 1.2); 19.3 joins wave 19 (depends on 18.2 in wave 18).
- **13.4 (added later)** joins wave 17 alongside 16.3/16.4/16.5 (depends on 13.3 in wave 15 and 10.1 in wave 12; no other task depends on it, so it does not block wave 17's frontend tasks). The counts above (64 leaf tasks) predate it and are now 65.

---

## Task Dependency Graph

```mermaid
graph TD
    T1[1. Bootstrap + authentic Kiro + submission + deploy-smoke 1.6] --> T2[2. Domain models]
    T1 -. 1.4 steering/hooks, 1.5 submission, 1.6 deploy-smoke .-> T1
    T2 --> T3[3. Evidence_Store schema]
    T3 --> T4[4. Correction #1 Clock-domain]
    T3 --> T5[5. Correction #3 Verdict finality]
    T4 --> T5
    T4 --> T6[6. Engine Stage 1 + server-controlled identity 6.4]
    T5 --> T6
    T6 --> T7[7. Stage 2 + Claim_Alignment]
    T3 --> T8[8. Contract validation/binding]
    T6 --> T8
    T7 --> T9[9. Fault Lab + Phantom_Success]
    T4 --> T9
    T9 --> T10[10. VERTICAL SLICE 10.1 + design system 10.3 + UI PoC 10.2]
    T8 --> T10
    T5 --> T10
    T1 --> T102FE[1.2 frontend skeleton]
    T102FE --> T10
    T103[10.3 design tokens] --> T102[10.2 UI PoC]
    T9 --> T11[11. Property + edge tests]
    T7 --> T11
    T94E[9.4 Fault scenario] --> T11
    T10 --> T12[12. REST API]
    T12 --> T13[13. Corrections #2 + #4 Fix/Retest]
    T9 --> T13
    T10 --> T14[14. CLI incl. CORE user-artifact 14.2]
    T3 --> T15[15. Security/privacy]
    T12 --> T16[16. Frontend full build]
    T10 --> T16
    T13 --> T16
    T12 --> T17[17. MCP + Kiro-assisted repair demo]
    T13 --> T17
    T16 --> T18[18. a11y + 3-min E2E arc]
    T17 --> T18
    T15 --> T19[19. Public live demo + replay]
    T18 --> T19
    T182[18.2 local 3-min arc] --> T193[19.3 local-build video]
    T193 --> T205[20.5 submission]
    T11 --> T20[20. Gates + submission]
    T19 --> T20
    T17 --> T20
    T1 --> T20

    classDef crit fill:#b30000,stroke:#000,color:#fff;
    classDef fe fill:#6a1b9a,stroke:#000,color:#fff;
    class T1,T2,T3,T4,T5,T6,T7,T9,T10,T12,T13,T18,T19,T20,T193,T205 crit;
    class T102FE,T16,T17,T103,T102 fe;
```

**Critical path (now includes FRONTEND, MCP, E2E, and release — not just the backend spine):**
1 → 2 → 3 → 4/5 → 6 → 7 → 9 → 10 → **10.3 (design tokens) → 10.2 (UI PoC)** → 12 → 13 → **16 (frontend)** → **17 (MCP + Kiro-assisted repair)** → **18.2 (local 3-min E2E arc) → 19.3 (local-build video) → 20.5 (submission)**.

The four corrections (4, 5, 13.2, 13.3) sit directly on this path. The frontend (10.3 design-before-PoC → 10.2, then 16), the Spectral_View (16.3), the MCP demonstration (17), and the three-minute arc (18.2) are explicitly on the critical path because Design + Presentation are 40% of the score. The **18.2 → 19.3 → 20.5** tail means the demonstration video and the submission are produced from the local build and are INDEPENDENT of hosting (19.1/19.2) — a hosting slip never deletes the video or the submission.

Execution waves for parallel scheduling (leaf sub-tasks only; tasks within a wave are independent, a wave runs only after all earlier waves complete):

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2"] },
    { "id": 1, "tasks": ["1.3", "1.4", "1.5", "1.6", "2.1"] },
    { "id": 2, "tasks": ["2.2"] },
    { "id": 3, "tasks": ["3.1", "4.1"] },
    { "id": 4, "tasks": ["3.2", "8.1"] },
    { "id": 5, "tasks": ["3.3", "4.2", "5.1", "9.1", "15.1"] },
    { "id": 6, "tasks": ["5.2", "6.1", "9.2", "13.1", "21.4"] },
    { "id": 7, "tasks": ["6.2", "8.2", "9.3", "13.2"] },
    { "id": 8, "tasks": ["6.3", "6.4"] },
    { "id": 9, "tasks": ["7.1"] },
    { "id": 10, "tasks": ["7.2"] },
    { "id": 11, "tasks": ["9.4"] },
    { "id": 12, "tasks": ["10.1", "11.1", "21.3"] },
    { "id": 13, "tasks": ["10.3", "11.2", "12.1", "14.1", "20.1"] },
    { "id": 14, "tasks": ["10.2", "12.2", "14.2", "15.2"] },
    { "id": 15, "tasks": ["13.3", "16.1", "17.1", "21.2"] },
    { "id": 16, "tasks": ["16.2", "17.2"] },
    { "id": 17, "tasks": ["13.4", "16.3", "16.4", "16.5"] },
    { "id": 18, "tasks": ["18.1", "18.2", "20.3", "21.1"] },
    { "id": 19, "tasks": ["19.1", "19.3", "20.2"] },
    { "id": 20, "tasks": ["19.2", "20.4", "20.5"] },
    { "id": 21, "tasks": ["21.5", "21.6"] }
  ]
}
```

> Note: `1.6` (early deployment smoke) was added to wave 1 (depends only on 1.1, 1.2). `9.4` now stands alone in wave 11 because `11.1` depends on it and moves to wave 12; the scenario therefore exists before any scenario-dependent property test runs. `10.3` (design tokens) moves to wave 13 and `10.2` (UI PoC consuming the tokens) to wave 14, enforcing design-before-PoC. `19.3` (local-build video, depends on 18.2) is placed in wave 19 independent of hosting (19.1). `20.5` (submission, depends on 20.2/17.2/19.3) stays in wave 20; `21.5`/`21.6` (bonus blog/social) depend on 20.5 and move to wave 21 (strictly later).

---

## Task Coverage Matrix

| Requirement | Covered by tasks |
|---|---|
| **R1** Outcome Contracts | 2.1, 3.1, 8.1, 8.2, 10.1, 12.1 |
| **R2** Independent Outcome Verification | 6.1, 6.3, 6.4, 9.3, 10.1, 11.1 |
| **R3** Explicit Outcome Verdict Semantics | 3.3, 4.1, 4.2, 5.1, 5.2, 6.1, 6.2, 6.3, 6.4, 7.1, 11.1, 11.2 |
| **R4** Claim Alignment | 7.2, 10.1, 11.1 |
| **R5** Evidence Provenance | 2.2, 3.1, 3.2, 3.3, 5.1, 10.1, 11.1, 15.1 |
| **R6** Controlled Fault Lab | 4.1, 6.3, 9.1, 9.2, 9.3, 9.4, 10.1, 11.2 |
| **R7** Haunted Investigation Interface | 1.2, 10.2, 10.3, 12.2, 16.1, 16.2, 16.3, 16.4, 18.1, 18.2, 20.3 |
| **R8** Fix and Retest | 12.2, 13.1, 13.2, 13.3, 16.5, 21.2 |
| **R9** Developer Integration | 14.1, 14.2 |
| **R10** Kiro Development + MCP | 1.3, 1.4, 17.1, 17.2, 18.2, 20.5 |
| **R11** Reliability, Privacy, Reproducibility | 1.1, 1.2, 1.3, 1.5, 1.6, 4.1, 15.1, 15.2, 19.1, 19.2, 19.3, 20.1, 20.2, 20.4, 20.5 |

| New / changed task | Role | Requirements |
|---|---|---|
| **1.4** Authentic Kiro steering + hooks up front | Steering/hooks created BEFORE features; recorded hook execution; seeded `KIRO_USAGE.md` | R10 |
| **1.5** Devpost submission + deployment skeleton | Early submission draft + reserved deployment target | R11 |
| **1.6** Early deployment smoke check (NEW) | Initial deploy/health smoke against the scaffold early, not deferred to December | R11 |
| **6.4** Server-controlled identity contract | `is_irreconcilable()` snapshot/source identity + source/Git evidence are server-controlled | R2, R3 |
| **10.2** Lightweight UI proof-of-concept (now consumes 10.3) | Competition-facing success-vs-violation + distinct Spectral reveal early, built on the 10.3 tokens | R7 |
| **10.3** Halloween visual design-system kickoff (now before 10.2) | Early design tokens + metaphor→state map consumed by 10.2/16.3/20.3 | R7 |
| **14.2** Core user-artifact verification (PROMOTED to P0) | Real user JSON artifact against a declared local contract via the core engine | R9 |
| **17.2** MCP retrieval + Kiro-assisted repair demonstration | Read-only MCP retrieval + documented Kiro-assisted fix tied to Fix/Retest with REAL test evidence (never fabricated) | R10 |
| **19.3** Local-build demonstration video production (NEW) | Three-minute video from a FUNCTIONING LOCAL build (depends on 18.2), independent of hosting | R11 |

| Mandatory correction | Implementation task(s) | Acceptance test task(s) |
|---|---|---|
| **#1 Clock-domain consistency** | 4.1, 4.2 | 4.2 (`test_engine_never_compares_clock_domains`, as-of under accelerated clock) |
| **#2 Fix/Retest API consistency** | 13.3 | 13.3 (`test_plain_comparison_without_git_is_200_unverified`, `test_fixretest_404_400_409_matrix`, `test_prove_fix_failed_guard_is_200_flagged`) |
| **#3 Verdict finality semantics** | 5.1, 5.2 | 5.2 (`test_current_verdict_selection_and_immutable_history`), 11.2 (`test_asof_reassessment_in_window_late_ingest`), 3.3 (`test_superseded_preserves_historical_asof`) |
| **#4 Git verification guard** | 13.2, 6.4 | 13.2 (`test_identical_source_digest_never_verified_git`), 6.4 (`test_is_irreconcilable_snapshot_identity_server_controlled`) |

Verification-contract named tests (Task 7 audit item): `test_is_irreconcilable_snapshot_identity_server_controlled` (6.4), `test_claim_cannot_author_independent_observation` (5.1, enforced in 9.3), `test_superseded_preserves_historical_asof` (3.3), and `test_identical_source_digest_never_verified_git` (13.2).

---

## Implementation Milestones (DATED: November 17 – December 4, 2026)

Deadline: **December 4, 2026, 5:00 PM Eastern.** December 4 is a **contingency day only** — all substantive work targets completion by **December 3**. Dates map to the validated waves; "parallelizable" means the listed waves can proceed concurrently across the backend/frontend tracks.

| Milestone | Dates | Tasks / waves | Critical-path? | Release-blocking GATE |
|---|---|---|---|---|
| **M1 — Bootstrap + authentic Kiro + models + first deploy smoke** | Nov 17–18 | Waves 0–2: 1.1, 1.2, 1.3, 1.4, 1.5, **1.6**, 2.1, 2.2 | Yes | Kiro steering/hooks committed with a recorded hook execution (R10 evidence); **first deployment smoke (1.6) green in the Nov 17–18 window — not deferred to December** |
| **M2 — Evidence store + the four corrections + engine** | Nov 19–22 | Waves 3–10: 3.x, 4.x, 5.x, 6.x (incl. 6.4), 7.x, 8.x | Yes | Verified-outcome correctness; clock-domain + verdict-finality corrections green |
| **M3 — Fault Lab + VERTICAL SLICE + UI PoC** | Nov 23–25 | Waves 11–13: 9.4, 11.1, 10.1, 10.2, 11.2, 12.1, 14.1, 20.1 | Yes | Real fault execution → VIOLATION/OVERCLAIM (Task 10.1); UI PoC renders a distinct Spectral reveal (Task 10.2); determinism + no-paid-LLM gates |
| **M4 — API + Fix/Retest + core CLI + design system** | Nov 25–27 | Waves 14–15: 10.3, 12.2, 14.2, 15.2, 13.3, 16.1, 17.1 | Yes | Reproducible Fix/Retest (VIOLATION→VERIFIED); core user-artifact path (`test_cli_real_user_json_artifact_verified`) |
| **M5 — Full frontend + Spectral_View + MCP/Kiro-assisted repair** | Nov 27–30 | Waves 16–17: 16.2, 17.2, 16.3, 16.4, 16.5 | Yes | Functional Spectral_View (three presentations); Kiro-assisted repair demonstration with test evidence (17.2) |
| **M6 — Accessibility + 3-minute E2E arc + visual polish** | Dec 1 | Wave 18: 18.1, 18.2, 20.3, 21.1* | Yes | Accessibility smoke pass; three-minute arc E2E (18.2) |
| **M7 — Public demo + local-build video + reproduction gates** | Dec 1–2 | Wave 19: 19.1, **19.3**, 20.2 | Yes | Functional public demonstration; **local-build three-minute video (19.3) produced from 18.2, independent of hosting**; clean-clone reproduction + 3-min arc CI gates |
| **M8 — Replay + deployment hardening** | Dec 2–3 | Wave 20: 19.2, 20.4, 20.5 | Yes | Recorded replay labeled LIVE vs RECORDED; deployment hardening |
| **M9 — Submission finalization** | Dec 3 | Wave 20 (20.5) and wave 21 optional 21.5*/21.6* | Yes | Submission checklist complete: judge instructions, YouTube video (from 19.3), OSS license, committed `.kiro/`, clean-clone path, Best Student Project eligibility, differentiation messaging — satisfiable from the local build + 19.3 video when hosting slips |
| **Contingency** | Dec 4 (before 5 PM ET) | buffer only | — | final submit |

**Parallelizable work (reference the waves):** backend engine (waves 3–11) and the frontend skeleton (1.2, wave 0) proceed in parallel; the early deploy smoke (1.6, wave 1) runs alongside bootstrap; from wave 13 the frontend track (10.3 → 10.2 → 16.x) runs beside the API/CLI/MCP track (12.x, 14.x, 17.x); security/privacy (15.1 wave 5, 15.2 wave 14) and property tests (11.1 wave 12, after 9.4 in wave 11) are independent of the UI track.

**Release-blocking GATES (all must be green to ship):** (1) verified-outcome correctness; (2) real fault execution; (3) functional Spectral_View; (4) Kiro usage evidence (steering/hooks + MCP + Kiro-assisted repair); (5) reproducible Fix/Retest; (6) accessibility; (7) functional public demonstration; (8) the three-minute presentation.

**Optional work to cut FIRST (in order):** 21.5*/21.6* (bonus blog/social) → 21.1* (Time_Warp) → 21.2* (Verification_Passport) → 21.3* (extra scenarios) → 21.4* (LLMBackedAgent). Then P1 breadth that is not a gate: 16.5 (before/after UI polish beyond the arc), 20.3 (visual polish beyond the design-system minimum).

**SCOPE-FREEZE TRIGGERS:** (consistent with dependencies — cutting HOSTING never implicitly deletes the independent local-build video (19.3) or the submission (20.5); 19.3/20.5/16.3/16.5/17.x/18.1 remain gate-required)
- If the **vertical slice (Task 10.1) is not green by end of Nov 25**, freeze backend scope: cut all of Task 21, defer 14.2's advanced edges, and concentrate the frontend track on 10.3 then 10.2 so the Spectral story still exists.
- If the **UI PoC (Task 10.2) is not green by end of Nov 26**, drop hosted deploy (19.1/19.2) to the offline clean-clone path, keep producing the three-minute video from the local build (19.3, which depends only on 18.2, not hosting), and keep the submission (20.5). Cutting hosting does NOT cut 19.3 or 20.5.
- If the **full frontend + Spectral_View (Task 16.3) is not green by end of Nov 30**, cut 20.3 visual polish and 16.5 beyond the arc, keep 10.2's distinct Spectral reveal as the demonstrated surface, and lock remaining effort onto 18.2 (the arc), 19.3 (local-build video) and 20.5 (submission).
- If **hosted deploy (19.1) slips past Dec 2**, ship the offline clean-clone path + the local-build YouTube video (19.3) as the demonstration (never as a substitute for a working application — the local build must be functional and runnable by judges). Hosting (19.1/19.2/20.4) is independently droppable; 19.3 and 20.5 proceed regardless.

---

## Critical-Path Risks

1. **Frontend + Spectral_View are now ON the critical path.** Design + Presentation are 40% of the score; a correct backend with a weak UI is not competition-ready. *Mitigation:* the UI PoC (10.2) and the design-system kickoff (10.3) land early (waves 13–14), de-risking the full build (16.x) and giving a defensible Spectral surface even under a scope freeze.
2. **Deployment independence.** Bundling all deployment into final polish risks a last-minute hosting failure. *Mitigation:* reserve the target early (1.5), run a first deployment smoke check EARLY (1.6, Nov 17–18) rather than deferring to December, begin an initial hosted deploy at 19.1, keep the app available through Jan 29, 2027 (20.4), and produce the three-minute video from a functioning local build via the dedicated Task 19.3 (depends on 18.2, NOT on hosting) so the video and submission (20.5) survive any hosting failure.
3. **Differentiation messaging.** Overclaiming invention of outcome verification would undercut credibility. *Mitigation:* 20.5 requires an explicit prior-art acknowledgement (naming the category, e.g. StateProof) plus the five concrete differentiators, and a tagline check against existing-product taglines.
4. **Cross-connection SQLite committed-read timing (Task 9.3).** The independent checker must observe exactly committed state at rollback, retry-within-window, and the deadline. *Mitigation:* per-run file-backed DB, explicit BEGIN/COMMIT, separate connections, Virtual_Clock-driven timing, integration tests for all three cases under both clocks.
5. **Getting the four corrections right early (Tasks 4, 5, 13.2, 13.3; reinforced by 6.4).** If clock-domain, finality, or server-controlled identity semantics leak wrong, every downstream verdict is suspect. *Mitigation:* front-loaded before the engine completes, each with a dedicated blocking test.
6. **Authentic Kiro usage as evidence, not compliance.** Technological Implementation is scored partly on effective Kiro usage. *Mitigation:* 1.4 creates steering/hooks up front with a recorded hook execution and a running `KIRO_USAGE.md`; 17.2 adds a genuine Kiro-assisted repair demonstration with test evidence.
7. **Schedule breadth to Dec 3.** The surface is wide. *Mitigation:* the Task 10 slice + 10.3 design tokens + 10.2 PoC are the hard target; hosting (Tasks 19.1/19.2/20.4), Task 21, and advanced 14.2 edges are independently droppable to the offline path + local-build video (19.3) via the scope-freeze triggers, while 19.3/20.5/16.3/16.5/17.x/18.1 remain gate-required.
8. **Integrity of Kiro-assisted repair evidence (17.2).** *Mitigation:* the repair episode must come from REAL development actions and tests with recorded before VIOLATION → after VERIFIED evidence — never fabricated or retrospectively invented.

---

## Deferred / Optional Items

Explicitly deferred so nothing is silently dropped. **Task 14.2 is NO LONGER deferred — it is a P0 core capability.**

- **Time_Warp advanced replay scrubber** (Task 21.1*) — the launch-critical timeline (16.4) ships; the scrubber is deferred (append-only history already supports it).
- **Verification_Passport export** (Task 21.2*).
- **Additional failure scenarios beyond Phantom_Success** (Task 21.3*).
- **LLMBackedAgent** (Task 21.4*) — interface preserved; never on the core demo path, preserving the no-paid-LLM gate. The CORE user-artifact path (14.2) is NOT this; it is P0.
- **Bonus Kiroween blog submission** (Task 21.5*) — optional bonus track.
- **Bonus social submission** (Task 21.6*) — optional bonus track.
- **Full automated accessibility coverage** — automated smoke checks (18.1) ship; exhaustive automation is supplemented by a documented manual pass. NOTE: basic accessibility (18.1) is itself gate-required and is NOT deferred.
- **Hosting (Tasks 19.1 hosted live, 19.2 recorded replay, 20.4 deployment hardening)** — independently droppable to the offline clean-clone path + the local-build video (19.3). Cutting hosting must NOT delete the independent local-build video (19.3) or the submission (20.5); 19.3/20.5/16.3/16.5/17.1/17.2/18.1 remain gate-required regardless of P0/P1 label.

---

## Five-Dimension Kiroween Readiness Matrix

The five official dimensions are equally weighted at 20% each ([Kiroween 2026 rules](https://kiroween.devpost.com/rules)).

| Dimension (20%) | Covering tasks | Release gate |
|---|---|---|
| **Potential Impact** | 2.1, 6.x, 7.2, 8.x, 14.1, **14.2 (real user artifact)** | Core user-artifact verification green (`test_cli_real_user_json_artifact_verified`) — the tool works on a developer's own artifact, not just the demo |
| **Technological Implementation (incl. effective Kiro usage)** | 3.x, 4.x, 5.x, 6.x, 11.1, 13.2, 13.3, 20.1; **Kiro: 1.4, 17.2** | Verified-outcome correctness + the four corrections green; authentic Kiro evidence (steering/hooks with recorded execution, MCP retrieval, Kiro-assisted repair) |
| **Design** | **10.3 (design system) → 10.2 (UI PoC)**, 16.2, 16.3, 16.4, 18.1, 20.3 | Functional Spectral_View with three distinct presentations; Halloween elements bound to real verification states |
| **Innovation/Idea** | 7.2 (verdict⟂claim), 9.x (controlled fault), 16.3 (Spectral), 13.x (before/after), 17.2 (Kiro-assisted repair) | Phantom_Success surfaced as an evidence-backed OVERCLAIM; the five differentiators stated with prior-art acknowledgement (20.5) |
| **Presentation** | 16.5, 18.2, 19.1, **19.3 (local-build video)**, 20.4, **20.5 (submission + differentiation)** | Three-minute arc E2E; functional public demonstration; three-minute video produced from a local build (19.3, independent of hosting); submission checklist complete |

---

## Notes

- **Costume Contest reality:** a correct backend without a compelling, FUNCTIONAL Halloween interface is NOT a competition-ready fallback. The functional UI (10.3 design tokens → 10.2 PoC, then 16.x), the Spectral_View (16.3), and the visual design (10.3, 20.3) are on the critical path.
- **Release-blocking priority rule:** any task required by a mandatory GATE stays REQUIRED even if labeled P1 — gate-required set: 16.3, 16.5, 1.4, 17.1, 17.2, 20.5, 19.3, 18.1. Hosting (19.1/19.2/20.4) is the only independently droppable block, and dropping it never deletes 19.3 or 20.5.
- **Authentic Kiro usage is up front, not end-of-project compliance:** steering rules and hooks are created in Task 1.4 BEFORE feature work, with a recorded hook execution and a running `KIRO_USAGE.md` seeded with the four corrections; the Kiro-assisted repair demonstration (17.2) comes after the backend exists and carries actual test evidence.
- **The core user-artifact path (14.2) is P0:** the product must be usable on at least one developer-provided JSON artifact against a declared local contract via the same verdict engine — no arbitrary code execution, no production credentials. Advanced framework integrations stay Optional (21.4).
- **Differentiation honesty:** the submission must NOT claim to have invented outcome verification; it acknowledges prior art (e.g. products such as StateProof) and states five concrete differentiators (controlled failure execution, interactive Spectral investigation, reproducible fault injection, before/after execution comparison, Kiro-assisted repair+retest).
- Sub-tasks marked with `*` (21.1–21.6) are optional/enhancement and are NOT implemented by default.
- The four mandatory corrections are front-loaded (Tasks 4, 5, 13.2, 13.3; reinforced by 6.4) with dedicated acceptance tests before or alongside the verdict engine and the Fix/Retest surface.
- Release gates (20.1, 20.2) are blocking in CI: determinism, no-paid-LLM, clean-clone reproduction, and the full three-minute E2E arc.
- Property-based tests use Hypothesis at ≥100 iterations tagged `Feature: hauntgraph-core, Property {n}`; the high-value subset is in 11.1, the remainder routed to example/integration/API/MCP/E2E tests per the design.
- A video alone is NOT an adequate substitute for a working application; the local build must be functional and judge-runnable, and the public app is kept available through Jan 29, 2027 (20.4). The demonstration video (19.3) is produced from the LOCAL build (depends on 18.2, not hosting) so a hosting failure never deletes the video or the submission (20.5).
- **First deployment attempt is EARLY:** Task 1.6 runs a deploy/health smoke in the Nov 17–18 window rather than deferring the first deployment to December.
- **Integrity:** the Kiro-assisted repair evidence (17.2) comes from REAL development actions and tests (recorded before VIOLATION → after VERIFIED), never a fabricated or retrospectively invented repair episode.
