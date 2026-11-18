---
inclusion: fileMatch
fileMatchPattern: ['backend/**/*.py']
---

# Backend Conventions — Python / FastAPI / Pydantic / SQLite

## Tooling (already configured in `backend/pyproject.toml`)

- **Format:** `black`, line length **100**, target `py311`.
- **Lint:** `ruff`, line length 100, rule set `E, W, F, I, B, UP` (pyflakes, pycodestyle, isort,
  bugbear, pyupgrade). Keep imports sorted by ruff's `I`.
- **Test:** `pytest` (+ `hypothesis`). `testpaths = ["tests"]`, `pythonpath = ["."]`.
- Run from `backend/`: `ruff check .`, `black --check .`, `pytest -q`.

## Models (Pydantic v2)

- Use Pydantic v2 (`model_config`, `field_validator`, `model_validator`), not v1 idioms.
- Enforce bounds at the model layer: `OutcomeContract` name 1–128 chars, 1–100 conditions;
  reject out-of-bounds at construction (`test_contract_models_validate_bounds`).
- Every domain record gets a **typed-ULID id** with a type prefix assigned on insert and never
  changed: `ctr_` contract, `cnd_` condition, `clm_` claim, `obs_` observation, `tli_` tool
  invocation, `fnd_` finding, `vdt_` verdict, `aln_` alignment, `mft_` manifest.
- Enums are closed sets — model them as `Enum`/`Literal`, validate exactly one value:
  - `observation_type` ∈ {positive, provisional_negative, authoritative_negative, checker_error}
  - `EvidenceClassification` ∈ {Recorded_Fact, Deterministic_Finding, Hypothesis, Unknown}
  - Observation `status` ∈ {active, superseded, absent}
  - Outcome_Verdict ∈ {VERIFIED, VIOLATION, PENDING, INCONCLUSIVE}
  - Claim_Alignment ∈ {MATCH, OVERCLAIM, UNDERCLAIM, NOT_ASSESSABLE}

## Store (SQLite)

- Distinct table per record type; contracts stored **separately** from observations and claims.
- `run_manifest` and the verdict/alignment history are **insert-only** — expose no update/delete
  path in the repository (`test_manifest_insert_only`, `test_verdict_history_append_only`).
- `ingestion_seq` comes from a per-store monotonic counter; `ingestion_ts` from the Virtual_Clock.
- Observation table has a CHECK on `observation_type`; index on exec / condition / `capture_ts` /
  `ingestion_seq`.
- Branch engine logic on `observation_type`, **never** on `Finding.kind`.

## API (FastAPI)

- Validation failures → **400** (empty contract, non-measurable condition, malformed body).
  Unknown id → **404**. Isolated env unavailable → **409**. Not equivalent (fix/retest) → **409**.
- **Fix/Retest consistency (Correction #2):** a plain comparison of two already-committed
  implementations returns **200** with `fix_evidence_status = unverified` and the correct
  `fix_case` — an unverified comparison is NOT an error status. `prove_fix=true` with a failed
  guard also returns **200** with `proof_requested_but_unverified=true`. Reserve error codes for
  404 / 400 / 409 only (`test_plain_comparison_without_git_is_200_unverified`).
- `/verdict` returns `{current, history}`. Every `/graph` node and edge resolves to a stored id.

## Security / privacy

- **Allowlist first:** drop non-allowlisted fields *before* write; pattern-based secret redaction
  is defense-in-depth only. No plaintext secrets stored or logged (R11).
- Public demo: fixed scenario set only; reject arbitrary paths/code/unbounded runtime; per-run
  temp DB, resource + rate caps, storage cap of 200 executions, append-only (no eviction), 503 `demo_storage_full`, operator-only offline reset, no public destructive endpoint.

## Testing

- Write **both** unit tests (specific examples, edge cases) and property-based tests (Hypothesis,
  ≥100 iterations) for new engine/store logic. Do not use mocks/fake data to pass a test.
- Property tests are tagged `Feature: hauntgraph-core, Property {n}` and link requirements via
  `**Validates: Requirements X.Y**`. Implement only named/numbered properties.
