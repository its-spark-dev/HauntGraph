"""Evidence_Store SQLite schema DDL and connection helpers (Task 3.1).

This module defines the full SQLite schema for every distinct evidence and
verdict record type exactly as specified in the approved design's "SQLite
schema (tables, columns, keys, indexes)" section. It is the *schema layer
only*: it creates tables, keys, foreign keys, enum CHECK constraints, and
indexes, and provides thin connection helpers. The repository layer — stable-id
minting, the monotonic ``ingestion_seq`` counter, logical ``ingestion_ts``
assignment, and insert-only ``run_manifest`` enforcement — belongs to Task 3.2
and is deliberately NOT built here.

Design guardrails encoded in the schema:

* **Record separation (R1.6).** Outcome contracts live in ``outcome_contract`` /
  ``contract_condition``, strictly separate from ``observation`` and
  ``execution_claim``. ``ExecutionClaim``, ``Observation``, and
  ``ToolInvocation`` are distinct tables.
* **Closed enum CHECKs.** ``observation_type``, ``tool_invocation.outcome``,
  ``execution_claim.reported_status``, ``observation.status``,
  ``verification_finding.kind``, ``outcome_verdict.verdict``,
  ``claim_alignment.alignment``, ``fix.change_reference_kind``, and
  ``fix.fix_evidence_status`` are CHECK-constrained to exactly the CLOSED enum
  value sets in :mod:`hauntgraph.models.enums`.
* **Three time concepts on evidence rows.** Logical ``capture_ts``, logical
  ingestion marker (``ingestion_seq`` monotonic + logical ``ingestion_ts``), and
  display-only wall-clock ``audit_ts``.
* **Append-only history.** ``outcome_verdict`` and ``claim_alignment`` hold
  multiple timestamped rows per execution; the composite
  ``(execution_id, recorded_at)`` index supports current/history replay. No
  UPDATE/DELETE semantics are implied by the schema.
* **Immutable manifest.** ``run_manifest`` is keyed by ``execution_id`` and is
  insert-only by contract. The schema documents this; full insert-only
  *enforcement* (no exposed UPDATE path) is Task 3.2.
* **Nullability.** ``verification_finding.condition_id`` and
  ``observation.condition_id`` are NULLABLE. ``finding_observation`` (join) may
  hold zero rows for an evidence-gap finding.

**Foreign-key enforcement.** SQLite leaves ``PRAGMA foreign_keys`` OFF by
default *per connection*. Callers MUST obtain connections through
:func:`connect` / :func:`connect_memory`, which turn it ON, so the FOREIGN KEY
constraints below are actually enforced.
"""

from __future__ import annotations

import sqlite3

#: The complete schema DDL, executed as one script by :func:`create_schema`.
#: Kept as a single ``str`` so it mirrors the design's schema section verbatim
#: and can be applied with ``executescript`` in one shot.
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS outcome_contract (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 128),
    version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(name, version)
);

CREATE TABLE IF NOT EXISTS contract_condition (
    id TEXT PRIMARY KEY,
    contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
    observable_source TEXT NOT NULL,
    predicate_json TEXT NOT NULL,
    observation_window_ms INTEGER NOT NULL DEFAULT 5000,
    required INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_condition_contract
    ON contract_condition(contract_id);

CREATE TABLE IF NOT EXISTS execution (
    id TEXT PRIMARY KEY,
    contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
    contract_version TEXT NOT NULL,          -- exactly one bound version
    scenario TEXT,
    implementation_version_label TEXT,
    change_reference TEXT,                    -- NULL unless a verified Fix
    start_ts TEXT,
    end_ts TEXT,
    is_fixture INTEGER NOT NULL DEFAULT 1,
    -- server-recorded clock backing of the run; display only, never a verdict input
    clock_backing TEXT CHECK (clock_backing IN ('manual', 'accelerated', 'real_time'))
);

CREATE TABLE IF NOT EXISTS execution_claim (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    reported_status TEXT NOT NULL            -- success|failure|unknown|non_terminal
        CHECK(reported_status IN
            ('success','failure','unknown','non_terminal')),
    detail_json TEXT NOT NULL,               -- allowlisted + redacted
    capture_ts TEXT NOT NULL,                -- LOGICAL capture time
    ingestion_seq INTEGER NOT NULL,          -- monotonic logical ingestion marker (as-of boundary)
    ingestion_ts TEXT NOT NULL,              -- LOGICAL ingestion time (Virtual_Clock now())
    audit_ts TEXT,                           -- wall-clock audit/display ONLY; never verdict logic
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_claim_exec ON execution_claim(execution_id);
CREATE INDEX IF NOT EXISTS idx_claim_ingestion_seq ON execution_claim(ingestion_seq);

CREATE TABLE IF NOT EXISTS observation (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    condition_id TEXT REFERENCES contract_condition(id),   -- NULLABLE
    source TEXT NOT NULL CHECK(length(source) > 0),
    observation_type TEXT NOT NULL
        CHECK(observation_type IN
            ('positive','provisional_negative',
             'authoritative_negative','checker_error')),
    capture_ts TEXT NOT NULL,                -- LOGICAL domain; window timing uses this
    ingestion_seq INTEGER NOT NULL,          -- monotonic per-store; deterministic as-of order
    ingestion_ts TEXT NOT NULL,              -- LOGICAL ingestion time (Virtual_Clock now())
    audit_ts TEXT,                           -- wall-clock audit/display ONLY; never verdict logic
    is_fixture INTEGER NOT NULL DEFAULT 1,
    timestamp_trusted INTEGER NOT NULL DEFAULT 1,
    -- Recorded_Fact|Deterministic_Finding|Hypothesis|Unknown
    classification TEXT NOT NULL
        CHECK(classification IN
            ('Recorded_Fact','Deterministic_Finding','Hypothesis','Unknown')),
    status TEXT NOT NULL DEFAULT 'active'    -- active|superseded|absent
        CHECK(status IN ('active','superseded','absent')),
    -- Task 3.3: ingestion_seq boundary at which this row's supersession/absent
    -- transition became visible. NULL while the row is active. Preserves the
    -- original row + original ingestion_seq so an as-of query at an earlier
    -- cutoff C sees the status that was in effect at C: the row is effectively
    -- 'active' when superseded_at_seq IS NULL OR superseded_at_seq > C.
    superseded_at_seq INTEGER,
    payload_json TEXT NOT NULL,              -- allowlisted + redacted
    -- Task 6.4: server-controlled provenance tag. Written ONLY by the
    -- repository's trusted checker path (write-once at insert, never updated);
    -- NULL for everything inserted through the generic path. All four are set
    -- together or all NULL. provenance_mac is an HMAC-SHA256 over the other
    -- columns (see store.repository); the key is NOT in this table.
    -- Preflight 2: condition_binding is a sha256 digest of the (condition id,
    -- contract version, observable source, predicate operator, expected) the
    -- checker evaluated. It is part of the all-or-none tag and the MAC.
    -- NOTE: this changes the observation table; existing dev databases must be
    -- deleted and recreated (there is no migration).
    producer_id TEXT,
    source_of_truth_id TEXT,
    snapshot_id TEXT,
    condition_binding TEXT,
    provenance_mac TEXT,
    CHECK(
        (producer_id IS NULL AND source_of_truth_id IS NULL
            AND snapshot_id IS NULL AND condition_binding IS NULL
            AND provenance_mac IS NULL)
        OR
        (producer_id IS NOT NULL AND source_of_truth_id IS NOT NULL
            AND snapshot_id IS NOT NULL AND condition_binding IS NOT NULL
            AND provenance_mac IS NOT NULL)
    )
);
CREATE INDEX IF NOT EXISTS idx_obs_exec ON observation(execution_id);
CREATE INDEX IF NOT EXISTS idx_obs_condition ON observation(condition_id);
CREATE INDEX IF NOT EXISTS idx_obs_capture ON observation(capture_ts);
CREATE INDEX IF NOT EXISTS idx_obs_ingestion_seq ON observation(ingestion_seq);

CREATE TABLE IF NOT EXISTS tool_invocation (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    tool_name TEXT NOT NULL,
    attempt_number INTEGER NOT NULL,         -- 1-based
    outcome TEXT NOT NULL                    -- committed|failed|rolled_back
        CHECK(outcome IN ('committed','failed','rolled_back')),
    capture_ts TEXT NOT NULL,                -- LOGICAL domain
    ingestion_seq INTEGER NOT NULL,          -- monotonic logical ingestion marker (as-of boundary)
    ingestion_ts TEXT NOT NULL,              -- LOGICAL ingestion time
    audit_ts TEXT                            -- wall-clock audit/display ONLY
);
CREATE INDEX IF NOT EXISTS idx_tli_exec ON tool_invocation(execution_id);

CREATE TABLE IF NOT EXISTS verification_finding (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    condition_id TEXT REFERENCES contract_condition(id),   -- NULL for execution-scoped findings
    -- support|evidence_gap|checker_error|conflict|untrusted_timestamp|conflicting_claims
    kind TEXT NOT NULL
        CHECK(kind IN
            ('support','evidence_gap','checker_error',
             'conflict','untrusted_timestamp','conflicting_claims')),
    classification TEXT NOT NULL
        CHECK(classification IN
            ('Recorded_Fact','Deterministic_Finding','Hypothesis','Unknown')),
    note TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_finding_exec
    ON verification_finding(execution_id);

-- evidence-gap findings reference ZERO observations; join table may be empty
CREATE TABLE IF NOT EXISTS finding_observation (
    finding_id TEXT NOT NULL REFERENCES verification_finding(id),
    observation_id TEXT NOT NULL REFERENCES observation(id),
    PRIMARY KEY (finding_id, observation_id)
);

-- APPEND-ONLY history: multiple timestamped rows per execution
CREATE TABLE IF NOT EXISTS outcome_verdict (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    verdict TEXT NOT NULL                    -- VERIFIED|VIOLATION|PENDING|INCONCLUSIVE
        CHECK(verdict IN
            ('VERIFIED','VIOLATION','PENDING','INCONCLUSIVE')),
    per_condition_json TEXT NOT NULL,
    -- Task 5.1: each history row is stamped with the LOGICAL evaluation_time and
    -- the committed ingestion boundary (seq_cutoff) ACTUALLY used for the
    -- evaluation. These drive deterministic current-verdict selection and tie
    -- the row to Preflight Correction #1's committed boundary.
    evaluation_time TEXT NOT NULL,
    seq_cutoff INTEGER NOT NULL,
    recorded_at TEXT NOT NULL                -- append-only history
);
CREATE INDEX IF NOT EXISTS idx_verdict_exec
    ON outcome_verdict(execution_id, recorded_at);

-- APPEND-ONLY history
CREATE TABLE IF NOT EXISTS claim_alignment (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    alignment TEXT NOT NULL                  -- MATCH|OVERCLAIM|UNDERCLAIM|NOT_ASSESSABLE
        CHECK(alignment IN
            ('MATCH','OVERCLAIM','UNDERCLAIM','NOT_ASSESSABLE')),
    recorded_at TEXT NOT NULL                -- append-only history
);
CREATE INDEX IF NOT EXISTS idx_alignment_exec
    ON claim_alignment(execution_id, recorded_at);

CREATE TABLE IF NOT EXISTS fix (
    id TEXT PRIMARY KEY,
    execution_before_id TEXT NOT NULL REFERENCES execution(id),
    change_reference TEXT NOT NULL,
    change_reference_kind TEXT NOT NULL      -- git_sha|diff_hash
        CHECK(change_reference_kind IN ('git_sha','diff_hash')),
    -- server-verified; only verified_git proves a genuine development-time fix
    fix_evidence_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(fix_evidence_status IN ('verified_git','unverified'))
);

CREATE TABLE IF NOT EXISTS retest (
    id TEXT PRIMARY KEY,
    fix_id TEXT NOT NULL REFERENCES fix(id),
    execution_after_id TEXT NOT NULL REFERENCES execution(id),
    equivalence_ok INTEGER NOT NULL,         -- task/contract/inputs/fault held constant
    proof_requested INTEGER NOT NULL DEFAULT 0   -- request carried prove_fix=true
);

-- immutable per-execution manifest; written once, never updated.
-- Insert-only ENFORCEMENT (no exposed UPDATE path) is Task 3.2; here the
-- single-row-per-execution PRIMARY KEY documents the one-manifest-per-run rule.
CREATE TABLE IF NOT EXISTS run_manifest (
    -- execution_id remains the one-manifest-per-execution uniqueness constraint
    -- (PRIMARY KEY). The model-minted stable mft_ id is persisted in `id` so a
    -- reloaded manifest preserves its stable identity unchanged (Preflight 2b).
    execution_id TEXT PRIMARY KEY REFERENCES execution(id),
    id TEXT NOT NULL,
    task_identity TEXT NOT NULL,
    contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
    contract_version TEXT NOT NULL,
    logical_input_digest TEXT NOT NULL,      -- hash of canonicalized logical inputs
    fault_config_digest TEXT NOT NULL,       -- hash of fault-injection configuration
    fault_seed INTEGER NOT NULL,
    implementation_version_label TEXT NOT NULL,
    source_digest TEXT,                      -- hash of implementation source
    change_reference TEXT,                   -- git_sha|diff_hash if a Fix was recorded
    report_db_identity TEXT NOT NULL,        -- run_uuid of the run-scoped report DB
    created_at TEXT NOT NULL
);
"""


def enable_foreign_keys(conn: sqlite3.Connection) -> None:
    """Turn ON per-connection foreign-key enforcement.

    SQLite disables ``PRAGMA foreign_keys`` by default on every new connection,
    so the FOREIGN KEY constraints in :data:`SCHEMA_SQL` are silently ignored
    unless this is run. All helpers here call it; callers that build their own
    connection MUST call it too.
    """
    conn.execute("PRAGMA foreign_keys = ON;")


def create_schema(conn: sqlite3.Connection) -> None:
    """Create every Evidence_Store table/index on ``conn`` (idempotent).

    Uses ``CREATE TABLE IF NOT EXISTS`` throughout, so calling it twice on the
    same database is safe. Foreign-key enforcement is (re)enabled on ``conn``
    as a convenience; it remains the caller's responsibility on any other
    connection to the same database.
    """
    enable_foreign_keys(conn)
    conn.executescript(SCHEMA_SQL)
    # additive migration for stores created before `retest.proof_requested` existed
    columns = {row[1] for row in conn.execute("PRAGMA table_info(retest)")}
    if "proof_requested" not in columns:
        conn.execute("ALTER TABLE retest ADD COLUMN proof_requested INTEGER NOT NULL DEFAULT 0")
    # additive migration for stores created before `execution.clock_backing` existed
    # (old rows stay NULL, which the API reports as 'unknown')
    columns = {row[1] for row in conn.execute("PRAGMA table_info(execution)")}
    if "clock_backing" not in columns:
        conn.execute(
            "ALTER TABLE execution ADD COLUMN clock_backing TEXT "
            "CHECK (clock_backing IN ('manual', 'accelerated', 'real_time'))"
        )
    conn.commit()


def connect(path: str) -> sqlite3.Connection:
    """Open a file-backed SQLite connection with FK enforcement ON.

    The returned connection uses :class:`sqlite3.Row` so callers can read
    columns by name. Pass ``":memory:"`` for an in-memory database, or prefer
    :func:`connect_memory` for that case.
    """
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    enable_foreign_keys(conn)
    return conn


def connect_memory() -> sqlite3.Connection:
    """Open an in-memory SQLite connection with FK enforcement ON."""
    return connect(":memory:")
