# KIRO_USAGE — Spec-Driven Engineering Corrections

This is a running record of specific engineering problems that HauntGraph's Kiro spec-driven
workflow (requirements → design → tasks, with steering + hooks) **caught and corrected before
they reached implementation**. Each entry states the problem, how the spec workflow surfaced it,
and the fix. It is seeded below with the corrections found during planning and is updated as work
proceeds (e.g. the Kiro-assisted repair demonstration lands under Task 17.2).

The supporting Kiro artifacts live alongside this file:
- Steering rules: [`.kiro/steering/`](.kiro/steering/) — encode the invariants below so the build
  is guided from the start (evidence integrity, clock-domain rule, "no claim ever authors an
  Observation", backend/frontend conventions, glossary).
- Hooks: [`.kiro/hooks/`](.kiro/hooks/) — automatic lint/format/test on save, with a recorded
  real execution under [`.kiro/hooks/evidence/`](.kiro/hooks/evidence/).

---

## Part A — The four pre-implementation corrections

These were found by reasoning through the requirements/design BEFORE the verdict engine was
built, so the engine is built correct-by-construction (Tasks 4, 5, 13.2, 13.3 are front-loaded).

### Correction #1 — Clock-domain consistency

- **Problem.** An early design mixed time domains: window/visibility decisions could read a
  wall-clock timestamp, while ingestion ordering used a different clock. Comparing a logical
  capture time against a wall-clock audit time would make verdicts depend on real elapsed time and
  on machine clock skew, and would make an accelerated-laboratory run disagree with a real-time run.
- **How the spec caught it.** Writing the explicit Outcome_Verdict semantics (R3) and the Fault
  Lab timing rules (R6 criterion 18 — window timing uses `capture_ts`, not ingestion time) forced
  the three time fields to be named and separated: logical `capture_ts`, the logical ingestion
  marker (`ingestion_seq` + `ingestion_ts`), and the **display-only** wall-clock `audit_ts`.
- **Fix.** The Virtual_Clock is the sole window time source (three backings: test, real-time,
  accelerated). As-of admissibility uses the logical marker only; `audit_ts` is never consulted in
  any verdict/visibility comparison. Enforced by Tasks 4.1/4.2 and guarded by
  `test_engine_never_compares_clock_domains` and the identical-result-under-both-clocks assertion.
  Captured as steering in [`.kiro/steering/20-clock-domain.md`](.kiro/steering/20-clock-domain.md).

### Correction #2 — Fix/Retest API returning unverified comparisons as an error

- **Problem.** A draft `/fix-retest` behavior treated "could not prove a verified Git fix" as an
  error response. That conflates *"the comparison ran and its result is unverified"* with *"the
  request was bad"* — it would hide legitimate before/after comparisons behind 4xx/5xx and
  mislead the UI into showing a failure where there was none.
- **How the spec caught it.** Enumerating the Fix/Retest response matrix (R8) against the HTTP
  status semantics made the inconsistency explicit: a plain comparison of two already-committed
  implementations is a *successful* operation whose evidence status is simply `unverified`.
- **Fix.** `POST /fix-retest` always returns **200** for a well-formed request and carries
  `fix_evidence_status`, `fix_case`, `equivalence_ok`, and `proof_requested_but_unverified`. Error
  codes are reserved for 404 (unknown id), 400 (malformed), and 409 (not equivalent).
  `prove_fix=true` with a failed guard is still **200** with `proof_requested_but_unverified=true`.
  Task 13.3; tests `test_plain_comparison_without_git_is_200_unverified`,
  `test_fixretest_404_400_409_matrix`, `test_prove_fix_failed_guard_is_200_flagged`.

### Correction #3 — Verdict finality: immutable append-only history + current selection

- **Problem.** An early model let a later re-evaluation overwrite an earlier Outcome_Verdict row.
  That destroys auditability (a VERIFIED could silently replace a prior INCONCLUSIVE with no trace)
  and makes historical "as-of" questions unanswerable — directly undermining the product's
  evidence-provenance promise (R5) and verdict semantics (R3).
- **How the spec caught it.** The provenance requirement (every verdict traceable, references
  retained even when superseded) is incompatible with in-place updates. Spelling out R5 forced an
  append-only history plus a deterministic "which row is current" rule.
- **Fix.** Each evaluation **appends** one immutable `outcome_verdict` row (and derived
  `claim_alignment` row) stamped with logical `evaluation_time` and `seq_cutoff`; no update/delete
  path exists. Current verdict = greatest `evaluation_time`, tie-broken by greatest `seq_cutoff`,
  then greatest row ULID; APIs return `{current, history}`. A prior row stays byte-for-byte
  unchanged after a new evaluation. Tasks 5.1/5.2; tests `test_verdict_history_append_only`,
  `test_current_verdict_selection_and_immutable_history`,
  `test_superseded_preserves_historical_asof`.

### Correction #4 — Git verification guard against identical source digests

- **Problem.** A draft "verified fix" path could label a Retest as `verified_git` based on a
  client-supplied commit SHA or label — even when the before and after source were byte-identical.
  That would let a re-run of the *same* code masquerade as a proven fix (a verification Phantom
  Success in our own tooling).
- **How the spec caught it.** R8's Fix/Retest requirements, combined with the evidence-integrity
  principle that identity must be **server-controlled** (reinforced by the Task 6.4 identity
  contract), made clear that a client label can never be sufficient proof.
- **Fix.** `verify_fix_evidence` requires BOTH `before.source_digest != after.source_digest` AND a
  server-confirmed Git before→after relationship. Identical digests short-circuit to `unverified`
  (`reexecution_no_new_fix`) regardless of any client label/SHA. Digests and Git relationships are
  computed from actual server-controlled source evidence. Tasks 13.2 (+ 6.4); test
  `test_identical_source_digest_never_verified_git`. Captured as an invariant in
  [`.kiro/steering/10-evidence-integrity.md`](.kiro/steering/10-evidence-integrity.md).

---

## Part B — Planning-phase dependency-graph corrections

The task plan was validated with a programmatic DAG check over the 64 leaf sub-tasks. The check
caught ordering defects that would have blocked parallel execution or caused tasks to run before
their real prerequisites existed.

### B1 — `11.1 → 9.4` hidden scenario dependency

- **Problem.** The property-based determinism test (Property 24, Task 11.1) must execute the real
  deterministic Fault Lab scenario, but the scenario itself (Task 9.4) was scheduled no earlier
  than the property suite. A scenario-dependent property test would have had nothing real to run
  against.
- **Fix.** Added the explicit edge `11.1 → 9.4`. 9.4 now stands alone in wave 11 and 11.1 moves to
  wave 12, so the scenario provably exists before any scenario-dependent property test runs.

### B2 — `20.2 → 18.2` clean-clone / three-minute-arc gate ordering

- **Problem.** The clean-clone reproduction and three-minute-arc CI release gates (Task 20.2)
  depend on the full local three-minute-arc E2E (Task 18.2). The original wave placement risked the
  gate task landing in the same or an earlier wave than the arc it gates — a wave-order violation.
- **Fix.** Corrected the dependency so 18.2 (wave 18) strictly precedes the gate work in 20.2
  (wave 19). Validation now reports zero wave-order violations.

### B3 — `21.5` / `21.6` bonus submissions vs `20.5`

- **Problem.** The bonus blog (21.5) and social (21.6) submissions depend on the finalized Devpost
  submission (20.5) but were not ordered strictly after it, which the DAG check flagged as a
  potential wave-order violation.
- **Fix.** 20.5 sits in wave 20 and 21.5/21.6 move to wave 21 (strictly later). The bonus tracks
  are optional and never block core eligibility.

### B4 — Design-before-PoC (`10.3 → 10.2`) and hosting-decoupled video (`19.3`)

- **Problem.** The UI proof-of-concept (10.2) was styled before the design tokens/metaphor map
  (10.3) existed, and the demonstration video + submission were coupled to hosting, so a hosting
  slip could have deleted the video.
- **Fix.** Added `10.2 → 10.3` so design tokens exist first (10.3 wave 13, 10.2 wave 14); added the
  local-build video task 19.3 depending on 18.2 (not on hosting 19.1), and pointed 20.5 at 19.3
  rather than the hosting-only 19.2. The submission is now satisfiable from the local build + the
  local-build video even if hosting slips.

---

## Part B2 — Implementation-phase engineering corrections

These were found while the verdict engine was being built, not during planning. They are recorded
as they happened, including the one that was a real defect in code already written.

### B2.1 — Stage 1 trusted `observation_type` alone (forged terminal evidence)

- **Symptom.** Stage 1 (`engine/stage1.py::evaluate_condition`) branched only on
  `Observation.observation_type` over admissible observations and never checked provenance. A
  client-built `authoritative_negative` inserted through the generic path (no server tag) produced
  VIOLATION, and a client-built `positive` produced a per-condition SATISFIED result, which aggregation would have turned into a VERIFIED verdict once Task 7 existed (so the defect was caught before it could reach an outcome verdict).
- **How it was found.** The Task 6.3 decision-table work built such an observation to probe the
  edge and saw VIOLATION. It was pinned as a strict xfail
  (`test_untagged_authoritative_negative_should_not_establish_violation`) plus a test documenting
  the buggy behaviour, instead of being silently changed.
- **Decision.** The product owner chose enforcement at the Stage-1 decision boundary over
  insert-time blocking. Blocking untagged negatives at insert would not stop forged positives, and
  a forged positive is the more damaging case (it would manufacture VERIFIED).
- **Fix.** `positive` and `authoritative_negative` now count toward SATISFIED / VIOLATION only if
  (i) the existing `ProvenanceVerifier` verifies the observation's server-issued tag, (ii) its
  `producer_id` is in an explicit, extensible authorized-producer set
  (`DEFAULT_TRUSTED_PRODUCERS`), and (iii) its verified `condition_binding` equals
  `condition_binding_digest(condition, contract_version)` for the condition being evaluated. The
  defaults fail closed: no verifier or no `contract_version` means no terminal evidence is trusted.
  Untrusted evidence is neither deleted nor mutated; it is listed on
  `ConditionEvaluation.excluded_untrusted_observation_ids` with an `evidence_gap` finding that the
  caller persists. `checker_error` and `provisional_negative` need no provenance because they can
  only move a result toward INCONCLUSIVE / PENDING. The strict xfail was removed and now passes;
  the test that pinned the old behaviour was replaced. Shared fixtures for trusted and untrusted
  evidence live in `backend/tests/trusted_fixtures.py`, and
  `backend/tests/test_forged_terminal_evidence.py` holds the regression tests.

### B2.2 — Earlier related corrections from Wave 8

- **`timestamp_trusted` added to the provenance MAC.** The trusted-timestamp flag decides
  admissibility, but it was not covered by the MAC, so it could be flipped without invalidating the
  tag. It is now MAC-covered.
- **`committed_seq_cutoff` supersession boundary.** The as-of cutoff did not cover a supersession
  boundary, which required a workaround in tests. `committed_seq_cutoff` now includes it, and the
  historical as-of tests rely on that.
- **Checker predicate binding.** Observations now carry a `condition_binding` digest of the
  proposition they answer, so two predicates over one committed state are different propositions,
  not a conflict. B2.1 builds on this by requiring the binding to match the condition under
  evaluation.

### B2.3 — `Observation.is_fixture` was caller-supplied and not tied to the execution
- **Gap.** `Observation.is_fixture` was a plain caller-supplied bool, not covered by the provenance
  MAC, and nothing tied it to the server-controlled `execution.is_fixture` row. Laboratory evidence
  could be relabeled as real (or the reverse) without detection, against R6.9/R11.7.
- **Fix.** The model field is now `bool | None` (default `None`). On every observation insert path
  (`insert_observation`, `TrustedObservationWriter.insert_checker_observation`, and
  `ingest_imported_observation` through them) the repository reads `execution.is_fixture` inside
  the write transaction, before allocating the sequence number. `None` stores the execution's value;
  an explicit value that differs raises `FixtureClassificationError` with no row written and no
  counter advance. The stored bool is part of the provenance MAC (label `hg-provenance-v4`), and
  the verifier returns False for a `None` or non-bool flag. `IndependentChecker` and
  `make_scenario_checker` now pass `None` and rely on derivation. The repository exposes no method
  that updates either `is_fixture` column; execution creation stays with Task 10.1.
- **Dev DB note.** The MAC label change invalidates tags in existing dev databases. Reset the dev
  DB (initial development, no production data).
- **Unchanged limit.** This is an in-process boundary. Anyone with raw database write access can
  read the key and relabel rows or re-forge tags.
  Tests: `backend/tests/test_fixture_provenance.py`.
### Verification honesty

- Hook auto-trigger remains **UNVERIFIED**. No auto-triggered Kiro Hook output has been observed
  for this work.
- The test runs behind these corrections were manual commands (`pytest`, `ruff`, `black`), not
  Kiro Hook activity, and must not be cited as hook evidence.

---

## Part C — Kiro-assisted repair demonstration (to be appended)

> Reserved for Task 17.2. After the backend exists, Kiro will query real execution evidence via
> the read-only MCP server and perform a genuine Kiro-assisted investigation + source fix tied to
> the Fix/Retest flow: a recorded **before VIOLATION**, a Kiro-assisted corrected implementation,
> and an **after VERIFIED** retest, with the before/after execution ids and passing retest
> evidence recorded here. This episode must come from REAL development actions — never fabricated.
