# Design Document

## Overview

HauntGraph is an evidence-driven **outcome verification product** for AI agents and automated workflows. Its single job is to investigate the gap between a *Reported Success* (what an Execution claims about itself) and a *Verified Outcome* (what HauntGraph can independently observe and check against a declared Outcome_Contract). When an Execution reports success while the declared postcondition was never established, HauntGraph names that failure mode **Phantom_Success** and surfaces it as an evidence-backed OVERCLAIM.

This product is not a database debugger and not a decorative Halloween dashboard. The haunted theme is a functional lens: the Spectral_View overlays the *claimed-but-unverified* state against *independently observed* reality, and every ghostly element binds to a real verification state. The build targets the Kiroween 2026 Costume Contest category and draws on three engineering angles: **Applied AI Systems** (agent outcome verification), **Backend & Platform Engineering** (deterministic verdict engine, evidence store, isolated fault lab), and **Developer Tooling** (a Python CLI and a read-only MCP integration for Kiro).

### Three-minute demo arc

1. **False Success** — The Phantom_Success Scenario runs its buggy implementation and reports `status=success`.
2. **Independent Verification** — An independent checker reads the committed SQLite report store and finds the expected record absent.
3. **Spectral Investigation** — The Investigation_Interface's Spectral_View reveals the OVERCLAIM: the claimed state ghosted over the observed reality.
4. **Evidence** — Every node and edge in the graph resolves to a stored Observation, Execution_Claim, Contract_Condition, or Verification_Finding.
5. **Genuine Fix** — The corrected implementation (bounded retry + independent persistence verification) is applied with a recorded source-change reference.
6. **Retest** — The same Scenario, contract version, inputs, and fault configuration run again under reset, isolated state.
7. **Verified Outcome** — The before/after comparison shows VIOLATION → VERIFIED, with both evidence sets referencing their Observations and Contract_Condition evaluations.

### Design goals

- **Truthful verdicts over flashy ones.** Absence of evidence is never a VIOLATION. Every Outcome_Verdict traces to recorded evidence.
- **Determinism.** The launch path is LLM-free and reproducible: a seeded fault, a Virtual_Clock, and a fixed Scenario produce identical results across clean-clone runs.
- **Strict evidence separation.** Self-reported Execution_Claim data and independently captured Observation data are distinct record types and are never reclassified into one another.
- **Realistic by December 4, 2026.** Favor a monolithic FastAPI backend, SQLite, and a single React frontend over distributed infrastructure.

### Non-goals

- No production monitoring, multi-tenant SaaS, or billing.
- No autonomous production remediation or unrestricted automatic code modification.
- No universal agent-framework support; the launch agent is a deterministic simulation.
- No write-capable MCP tooling.
- No claim that passing explicit checks proves arbitrary semantic correctness.

---

## Architecture

### System context (C4 level 1)

```mermaid
graph TB
    Engineer["Engineer / Judge<br/>(investigates outcomes)"]
    Kiro["Kiro<br/>(spec-driven dev + MCP client)"]
    subgraph HG["HauntGraph System"]
        Core["Verification engine,<br/>evidence store, fault lab,<br/>investigation UI, CLI, MCP"]
    end
    DemoEnv["Isolated Demonstration Environment<br/>(temp SQLite report store per run)"]

    Engineer -->|declares contracts, runs scenarios,<br/>investigates| HG
    Kiro -->|read-only MCP evidence retrieval| HG
    HG -->|executes isolated scenarios,<br/>independent persistence checks| DemoEnv
    DemoEnv -.->|committed-state observations| HG
```

The isolated demonstration environment holds a throwaway SQLite report store per run. It never touches production systems, external network endpoints, or shared persistent stores.

### Container / component view

```mermaid
graph TB
    subgraph Frontend["Frontend (React + TypeScript + React Flow)"]
        UI["Investigation_Interface<br/>comparison panels, evidence graph,<br/>Spectral_View, timeline"]
    end

    subgraph Backend["Backend (Python + FastAPI + Pydantic)"]
        API["REST API"]
        VE["Verification_Engine"]
        FL["Fault_Lab"]
        SR["Scenario_Runner"]
        ES["Evidence_Store (SQLite)"]
        VC["Virtual_Clock<br/>(injectable dependency)"]
        MCP["MCP_Server<br/>(strictly read-only)"]
    end

    CLI["Developer_CLI (Python)"]
    Kiro["Kiro (MCP client)"]
    ReportStore["Report Store<br/>(isolated SQLite per run)"]

    UI -->|HTTP JSON| API
    CLI -->|in-process / HTTP| VE
    Kiro -->|MCP read-only| MCP

    API --> VE
    API --> FL
    FL --> SR
    SR -->|writes claims + observations| ES
    SR -->|persistence attempt| ReportStore
    VE -->|reads evidence| ES
    VE -->|independent check: separate connection| ReportStore
    VE --> VC
    SR --> VC
    MCP -->|read-only queries| ES
```

The Virtual_Clock is injected into both the Scenario_Runner and the Verification_Engine so Observation_Window timing is deterministic. The MCP_Server shares the Evidence_Store with the engine but holds only read queries.

---

## Components and Interfaces

This section covers component responsibilities, the trust boundaries between them, the agent-style execution path, and the external REST and MCP interface contracts.

### Component responsibilities

| Component | Responsibility | Inputs | Outputs | Key requirements |
|---|---|---|---|---|
| Investigation_Interface | Present Reported_State vs Verified_Outcome, evidence graph, Spectral_View, timeline; accessible + reduced-motion | REST responses | Rendered investigation views | R7 |
| REST API (FastAPI) | Validate and route requests; expose contracts, scenarios, executions, verdicts, fix/retest, events | HTTP requests (Pydantic) | HTTP JSON responses | R1, R6, R8, R9 |
| Verification_Engine | Classify evidence, evaluate per-condition results, aggregate Outcome_Verdict, derive Claim_Alignment, emit Verification_Findings | Observations, Execution_Claims, Contract_Conditions, Virtual_Clock | Outcome_Verdict, Claim_Alignment, Verification_Findings | R2, R3, R4, R5 |
| Evidence_Store (SQLite) | Persist distinct record types with stable IDs and dual timestamps; enforce allowlist + redaction | Records to store | Stored, queryable evidence | R1, R5, R6, R11 |
| Fault_Lab | Provide isolated, deterministic Scenarios incl. Phantom_Success; manage isolation + fixture tagging | Scenario config, fault toggle | Executed runs | R6, R11 |
| Scenario_Runner | **Orchestrate** a run: create the run-scoped report DB, record the run manifest, invoke tool execution, trigger the independent checker, record claims + observations | Scenario definition, seed, Virtual_Clock | Execution_Claim + Observations + ToolInvocations + run manifest in store | R6, R8 |
| Tool execution | Perform the persistence **attempt** against the run-scoped report DB and return a **self-report**; records a ToolInvocation per attempt | Payload, run DB handle | Tool return value (→ Execution_Claim), ToolInvocation records | R6 |
| Independent checker | Open a **separate** connection to the run-scoped report DB, read **committed** state, emit an independently captured Observation | Run DB identity, condition, Virtual_Clock | Observation (`source=independent`) | R2, R6 |
| Developer_CLI | Evaluate a supported sample or a scoped local artifact; print verdict + alignment + findings | CLI args | stdout + exit status | R9 |
| MCP_Server | Expose read-only investigation tools to Kiro; explicit empty results; no mutation | MCP tool calls | Evidence records (read) | R10 |
| Virtual_Clock | Deterministic, injectable time source for window evaluation | advance/now calls | Current logical time | R3, R6 |

### Storage and trust boundaries

**Record-type boundary (R5).** Execution_Claim and Observation are stored in separate tables with separate Pydantic models. No code path converts one into the other. A self-reported claim can never be relabeled as an independent Observation.

**Trustworthy observation-source boundary (structural, not advisory).** Three roles live on **distinct code paths** with **distinct inputs** and write **distinct record types**, so a self-report cannot be laundered into an independent Observation:

1. **Tool execution** receives the payload and a handle to the run-scoped report DB. Its only outputs are (a) a return value that the Scenario_Runner records as an **Execution_Claim** and (b) one **ToolInvocation** record per attempt. It never writes an Observation.
2. **Independent checker** receives only the run-scoped DB *identity* (a path) and the condition; it opens its **own** connection, reads **committed** state, and its only output is an **Observation** with `source=independent`. It never receives or inspects the tool's return value.
3. **Evidence_Store** persists `execution_claim`, `observation`, and `tool_invocation` as separate tables with separate Pydantic models.

Because the checker's input set excludes the tool return value entirely, there is no code path by which a claim can become an Observation. The agent's return value becomes an Execution_Claim; the checker's committed read becomes an Observation. This separation is what lets HauntGraph distinguish a true outcome from a reported one.

```mermaid
graph LR
    subgraph Claim["Claim side (self-reported, untrusted)"]
        Agent["Agent / workflow return value"] --> EC["Execution_Claim record"]
    end
    subgraph Obs["Observation side (independent, trustworthy)"]
        Checker["Independent checker<br/>(separate connection, committed read)"] --> OB["Observation record"]
    end
    EC -. never reclassified .-> OB
```

### Agent-Style Execution Path

#### Pipeline

Every arrow below is backed by a **real executed event recorded as a stored record** — a ToolInvocation per attempt, one Execution_Claim for the self-report, and one Observation per committed read. The sequence is not narrative: the evidence graph is a projection of exactly these records.

```mermaid
sequenceDiagram
    participant W as Agent/Workflow (ToolCallingAgent)
    participant T as Tool (report persistence)
    participant DB as Run-scoped Report DB (SQLite file)
    participant ES as Evidence_Store
    participant CK as Independent Checker
    participant VE as Verification_Engine

    W->>T: invoke persist_report(payload)
    T->>DB: BEGIN; INSERT report (attempt 1)
    Note over T,DB: transient first-write fault → ROLLBACK (no commit)
    T->>ES: record ToolInvocation(attempt=1, outcome=rolled_back)
    T-->>W: tool returns (buggy path: swallows failure)
    W->>ES: record Execution_Claim(status=success)
    Note over W,ES: self-reported, untrusted
    VE->>CK: run independent persistence check (DB path only)
    CK->>DB: SELECT report (separate connection, committed read)
    DB-->>CK: row absent
    CK->>ES: record Observation(source=independent, observation_type=provisional_negative)
    Note over VE,CK: before deadline → provisional; at deadline → authoritative_negative
    VE->>ES: read claim + observations + tool invocations + conditions
    VE->>VE: per-condition eval → aggregate Outcome_Verdict (VIOLATION)
    VE->>VE: derive Claim_Alignment (success vs VIOLATION → OVERCLAIM)
    VE->>ES: append Verification_Findings + verdict + alignment history rows
```

#### Simulated vs real LLM-backed agent

The launch path uses a **deterministic, LLM-free** agent. We define a `ToolCallingAgent` abstraction with a single method contract: given a task definition and a tool registry, run the task and return a self-reported result.

- **`SimulatedAgent`** (launch): a deterministic implementation that invokes the persistence tool and reports success/failure according to the Scenario's buggy or corrected logic. No network, no LLM, fully seeded. This is the only implementation exercised in the demo.
- **`LLMBackedAgent`** (future, not required): a later implementation that would delegate tool choice to a real model. It slots into the same `ToolCallingAgent` interface. It is explicitly out of scope for the launch and never on the core demo path, so the no-paid-LLM guarantee (R11) holds.

The distinction matters because the verification engine does not care which implementation produced the Execution_Claim; it only evaluates independent Observations against Contract_Conditions. The agent is swappable; the verdict logic is not.

#### Run-scoped report DB and SQLite transaction visibility

**One file-backed SQLite DB per run.** Each flagship run creates a dedicated temporary file-backed report database. Naming/location scheme:

```
{system_temp_dir}/hauntgraph/reports/{run_uuid}.sqlite3
```

where `run_uuid` is a fresh UUIDv4 minted by the Scenario_Runner at run start and recorded in the run manifest (`report_db_identity`). The file is created at run start and removed (or evicted) after the run's evidence has been persisted to the Evidence_Store. A **file-backed** DB (not `:memory:`) is required for the flagship precisely so the independent checker's *separate connection* can read committed state. In-memory DBs are acceptable only in unit tests that control cross-connection visibility explicitly (e.g. a shared-cache URI); the flagship always uses a per-run file.

**Transaction behavior (rollback → retry → deadline verification).**

```mermaid
sequenceDiagram
    participant T as Tool execution
    participant DB as Run-scoped Report DB
    participant CK as Independent Checker
    participant VC as Virtual_Clock

    T->>DB: BEGIN (attempt 1)
    T->>DB: INSERT report
    Note over T,DB: seeded transient fault → ROLLBACK (nothing committed)
    Note over T: buggy path stops here; corrected path retries
    T->>DB: BEGIN (attempt 2, within bounded retry policy)
    T->>DB: INSERT report; COMMIT
    CK->>DB: SELECT (separate connection, committed read) → row present
    Note over CK,VC: capture_ts <= deadline → positive Observation (SATISFIED)
    Note over CK,VC: if still absent at deadline → committed read establishes authoritative_negative
```

- The **persistence attempt** and the **independent verification** use *separate* SQLite connections.
- The independent checker reads **committed state only** (default journal/WAL read semantics; it never shares an uncommitted transaction with the writer).
- The write attempt runs inside an explicit transaction (`BEGIN ... COMMIT`). The transient first-write fault forces a **ROLLBACK** (or the commit simply never happens), so **no committed row exists**; the checker legitimately observes absence as a `provisional_negative`.
- On the corrected path, a **bounded retry** (max attempts, e.g. 3; delay driven by the Virtual_Clock) commits the row before the Observation_Window deadline; the checker's later committed read observes presence as a `positive` Observation (delayed consistency within the window).
- The **authoritative deadline verification** is a committed read the checker performs **at or after** the deadline. If the row is still absent then, that read produces an `authoritative_negative` Observation (a trusted terminal negative valid for the window), which is what establishes VIOLATION — not the earlier provisional read.

This makes "the agent said success but the row isn't there" a real, observable fact rather than a scripted result.

### External interface contracts (REST and MCP)

The REST API and the read-only MCP tool contracts are specified in full in the [API and MCP Interface Contracts](#api-and-mcp-interface-contracts) section below. In summary, the Investigation_Interface and Developer_CLI consume the FastAPI REST endpoints, while Kiro consumes the strictly read-only MCP_Server tools; both surfaces return records keyed by the same stable Evidence_Store identifiers.

---

## Data Models

This section defines the domain models, the SQLite schema, and the evidence-provenance rules (identifiers, timestamps, and classification).

### Entity relationships

```mermaid
erDiagram
    OUTCOME_CONTRACT ||--o{ CONTRACT_CONDITION : contains
    OUTCOME_CONTRACT ||--o{ EXECUTION : "bound (one version)"
    EXECUTION ||--|| RUN_MANIFEST : "recorded (immutable)"
    EXECUTION ||--o{ EXECUTION_CLAIM : "self-reports"
    EXECUTION ||--o{ OBSERVATION : "independently observed"
    EXECUTION ||--o{ TOOL_INVOCATION : "executes (attempts)"
    EXECUTION ||--o{ OUTCOME_VERDICT : "produces (history)"
    EXECUTION ||--o{ CLAIM_ALIGNMENT : "produces (history)"
    EXECUTION ||--o{ VERIFICATION_FINDING : yields
    CONTRACT_CONDITION ||--o{ VERIFICATION_FINDING : "referenced by (0..1)"
    OBSERVATION ||--o{ VERIFICATION_FINDING : "referenced by (0..n)"
    EXECUTION ||--o| FIX : "may have"
    FIX ||--|| RETEST : drives
    RETEST ||--|| EXECUTION : "after-run execution"
    EXECUTION ||--|| IMPLEMENTATION_VERSION : "recorded for"
```

`VERIFICATION_FINDING` relates to `CONTRACT_CONDITION` as `0..1`: execution-scoped findings (e.g. `conflicting_claims`) carry `condition_id = NULL`. `OUTCOME_VERDICT` and `CLAIM_ALIGNMENT` are append-only histories (`0..n` timestamped rows per execution). `RUN_MANIFEST` is written once per execution and is immutable thereafter.

### Identifier scheme

Every evidence record carries a **stable, unique, immutable** identifier: a type-prefixed ULID, e.g. `obs_01J...`, `clm_01J...`, `fnd_01J...`, `cnd_01J...`, `ctr_01J...`, `exe_01J...`, `vdt_01J...`, `aln_01J...`, `tli_01J...` (ToolInvocation), `mft_01J...` (run manifest). ULIDs are lexicographically sortable by creation time, which is used as the **deterministic tie-break** for timeline ordering when two events share a Capture_Timestamp (never a substitute for Capture_Timestamp as the primary order key). The ID is assigned on insert and never changes.

**Superseded / deleted references (R5).** References are never silently dropped. When an Observation is superseded or deleted, the row is *retained* with a `superseded` / `absent` status flag; a Verification_Finding that referenced it keeps the identifier and the UI indicates the referenced Observation as superseded or absent.

### Timestamps and clock domains

**Two clock domains, never mixed.** HauntGraph distinguishes two clock domains and the engine **never compares timestamps across them**:

1. **Logical time (Virtual_Clock domain).** All verdict logic — Observation_Window math, Capture_Timestamp semantics, as-of visibility, and verdict evaluation — operates exclusively in logical time produced by the Virtual_Clock `now()`. Under the accelerated public clock this logical time is *advanced* rather than waited out, so logical-domain comparisons remain valid regardless of how much wall-clock time elapsed.
2. **Wall-clock audit time (real-world record-keeping).** A separate real-world timestamp (an `audit_ts` field) used only for operational logging, display, and audit/provenance. It is **never** an input to any satisfaction, contradiction, as-of, or expiry comparison.

Because the two domains are never compared to each other, accelerating the Virtual_Clock cannot corrupt verdict logic: every comparison the engine performs (`capture_ts <= now`, `ingestion_marker <= now`, `capture_ts <= window_expiry`) is between **logical-domain** values only.

The engine uses **four distinct logical-domain times** plus a logical ingestion marker, and is explicit about which drives which decision:

| Time (logical domain unless noted) | Meaning | Drives |
|---|---|---|
| **Capture_Timestamp** (`capture_ts`, logical) | logical time at which the underlying fact/event occurred or was captured at its source | all Observation_Window satisfaction/contradiction decisions; primary timeline order key |
| **Logical ingestion marker** (`ingestion_seq`, monotonic; and optional logical `ingestion_ts`) | the deterministic ingestion boundary at which the Evidence_Store admitted the record | as-of visibility only (what was ingested as of an evaluation); never window timing |
| **Evaluation time** (logical) | the Virtual_Clock `now()` at which the engine computed a particular verdict | which verdict-history row is produced, and whether the window is open vs expired at that moment |
| **Deadline** (window expiry, logical) | `start + observation_window_ms` (both in logical time) | the horizon for satisfaction; the point at/after which an absent-record read becomes an `authoritative_negative` |
| **Wall-clock audit timestamp** (`audit_ts`, real time) | real-world time the record was written, for logging/display | audit/provenance/display **only**; never any verdict comparison |

- **Capture_Timestamp** — logical; used for all Observation_Window timing and as the primary timeline sort key.
- **Logical ingestion marker** — the engine's as-of visibility boundary is the **monotonic `ingestion_seq`** (a per-store monotonically increasing sequence assigned on insert), optionally paired with a logical `ingestion_ts` stamped from the Virtual_Clock `now()` at store-write. As-of visibility uses this **logical** marker, **never** the wall-clock `audit_ts`. `ingestion_seq` gives a deterministic, clock-independent ingestion order even when two records share a logical `ingestion_ts`.
- **Wall-clock audit timestamp (`audit_ts`)** — never used for window timing or as-of visibility; display/audit only.
- **Timestamp-less import** — an imported Observation with no Capture_Timestamp is **rejected**; a Verification_Finding records the missing timestamp; it is not stored as a Recorded_Fact (R5.12).
- **Late timestamp** — a satisfying Observation whose (logical) Capture_Timestamp is *after* window expiry does **not** count as satisfying (R3.13, R6.19).
- **Untrusted timestamp** — an Observation whose timestamp cannot be trusted is flagged and **not used** to satisfy or contradict; a Verification_Finding records the condition (R6.20).

> **Clock-domain note on the four-times model used elsewhere.** Where later sections refer to "Capture_Timestamp", "Ingestion_Timestamp", "evaluation time", and "deadline", every one of those is a **logical-domain** value. The earlier term "Ingestion_Timestamp" is realized concretely as the **logical ingestion marker** (`ingestion_seq`, with optional logical `ingestion_ts`); the wall-clock `audit_ts` is a separate, display-only field and is not one of the four verdict-logic times.

### Evidence_Classification

Each evidence item carries exactly one of `Recorded_Fact`, `Deterministic_Finding`, `Hypothesis`, `Unknown`. A causal explanation not derived by a defined rule from Recorded_Facts is labeled `Hypothesis`. An absent-evidence gap is `Unknown` and references the unmet Contract_Condition. **Rule:** an item classified `Hypothesis` or `Unknown` is never rendered as a `Recorded_Fact` in any output surface.

### Observation discriminator (`observation_type`) and why it exists

The verdict engine must distinguish *what an Observation asserts about a condition* — affirmatively present, early-absent, authoritatively-absent, or no-result. An earlier design draft read `o.kind == "checker_error"` while iterating Observations, but `kind` is a field on **VerificationFinding**, not on Observation — a bug, because the engine was reading a field that does not exist on the object being iterated. We fix this by giving Observation its own explicit discriminator rather than reusing `Finding.kind`.

`observation_type` is an enum on the Observation model and schema with four values, each independently justified:

| `observation_type` | Meaning | Why a distinct value is needed |
|---|---|---|
| `positive` | the condition's postcondition predicate is affirmatively observed **true** at capture time | the only value that can satisfy a condition; must be separable from any negative |
| `provisional_negative` | an **early** read (before the deadline) that the expected state is **absent**, with no trusted terminal contradiction | must NOT by itself cause VIOLATION (R6.13); it may later be superseded by a `positive` under delayed consistency |
| `authoritative_negative` | a **trusted terminal/authoritative** negative check valid for the window (e.g. the committed read performed at the deadline) | the only negative that can establish VIOLATION (R6.15, R6.17); distinct from a provisional read |
| `checker_error` | the checker failed to produce a result for this condition | forces INCONCLUSIVE for the condition (R3.10) and must never be read as either present or absent |

The discriminator is carried on the Observation (independent capture) and is orthogonal to `Finding.kind` (which describes what a *Finding* records). Keeping `provisional_negative` and `authoritative_negative` separate is what lets the engine honor "absence of evidence is not a verified negative" (R6.17): only `authoritative_negative` contradicts a condition.

The engine also relies on these existing Observation fields, all retained: `timestamp_trusted` (exclude untrusted-timestamp Observations — R6.20), `status` ∈ {`active`, `superseded`, `absent`} (only `active` Observations are evaluated), `capture_ts` (window timing), `condition_id` (relevance filter).

### Domain models (Pydantic, illustrative)

```python
class ContractCondition(BaseModel):
    id: str                      # cnd_<ulid>
    observable_source: str       # names the source the checker reads
    predicate: Predicate         # decidable, yields true/false
    observation_window_ms: int = 5000   # per-condition override of the 5s default
    required: bool = True

class OutcomeContract(BaseModel):
    id: str                      # ctr_<ulid>
    name: str = Field(min_length=1, max_length=128)
    version: str
    conditions: list[ContractCondition] = Field(min_length=1, max_length=100)

class ExecutionClaim(BaseModel):
    id: str                      # clm_<ulid>
    execution_id: str
    reported_status: Literal["success", "failure", "unknown", "non_terminal"]
    detail: dict                 # allowlisted, redacted

ObservationType = Literal["positive", "provisional_negative",
                          "authoritative_negative", "checker_error"]

class Observation(BaseModel):
    id: str                      # obs_<ulid>
    execution_id: str
    condition_id: str | None
    source: str                  # non-empty; independent capture
    observation_type: ObservationType   # discriminator the engine iterates on
    capture_ts: datetime         # LOGICAL (Virtual_Clock) domain; window timing
    # --- logical ingestion marker: the engine's as-of visibility boundary ---
    ingestion_seq: int           # monotonic per-store sequence (deterministic as-of boundary)
    ingestion_ts: datetime       # LOGICAL ingestion time (Virtual_Clock now() at store-write)
    # --- wall-clock audit timestamp: display/audit ONLY, never verdict logic ---
    audit_ts: datetime | None = None   # real-world wall-clock time; not a verdict input
    is_fixture: bool             # scenario/lab data flag
    timestamp_trusted: bool = True
    classification: EvidenceClassification
    status: Literal["active", "superseded", "absent"] = "active"
    payload: dict                # allowlisted, redacted

class ToolInvocation(BaseModel):
    id: str                      # tli_<ulid>
    execution_id: str
    tool_name: str
    attempt_number: int          # 1-based per execution
    outcome: Literal["committed", "failed", "rolled_back"]
    capture_ts: datetime         # LOGICAL (Virtual_Clock) domain
    ingestion_seq: int           # monotonic logical ingestion marker (as-of boundary)
    ingestion_ts: datetime       # LOGICAL ingestion time
    audit_ts: datetime | None = None   # wall-clock; display/audit only

class VerificationFinding(BaseModel):
    id: str                      # fnd_<ulid>
    execution_id: str
    condition_id: str | None     # NULL for execution-scoped findings (e.g. conflicting_claims)
    observation_ids: list[str]   # may be empty for evidence-gap findings
    kind: Literal["support","evidence_gap","checker_error",
                  "conflict","untrusted_timestamp","conflicting_claims"]
    classification: EvidenceClassification
    note: str

class OutcomeVerdictRecord(BaseModel):
    id: str                      # vdt_<ulid>
    execution_id: str
    verdict: Literal["VERIFIED","VIOLATION","PENDING","INCONCLUSIVE"]
    per_condition: dict[str, str]  # condition_id -> SATISFIED/VIOLATION/PENDING/INCONCLUSIVE
    recorded_at: datetime        # append-only history

class ClaimAlignmentRecord(BaseModel):
    id: str                      # aln_<ulid>
    execution_id: str
    alignment: Literal["MATCH","OVERCLAIM","UNDERCLAIM","NOT_ASSESSABLE"]
    recorded_at: datetime        # append-only history

class Fix(BaseModel):
    id: str
    execution_before_id: str
    change_reference: str        # claimed Git commit SHA or diff hash
    change_reference_kind: Literal["git_sha","diff_hash"]
    fix_evidence_status: Literal["verified_git","unverified"]  # server-verified; only
                                 # verified_git is proof of a genuine development-time fix

class ImplementationVersion(BaseModel):
    execution_id: str
    label: str
    change_reference: str | None # a label alone is insufficient proof

class RunManifest(BaseModel):
    """Immutable per-Execution record of exactly what was run.
    Written once at run start; never updated. Drives the Fix & Retest
    equivalence check so equivalence is computed from stored data,
    not client-supplied free text."""
    execution_id: str            # primary key
    task_identity: str           # stable id of the task definition
    contract_id: str             # ctr_<ulid>
    contract_version: str
    logical_input_digest: str    # hash of canonicalized logical inputs
    fault_config_digest: str     # hash of fault-injection configuration
    fault_seed: int              # seed for deterministic injection
    implementation_version_label: str
    source_digest: str | None    # hash of the implementation source (diff/source)
    change_reference: str | None # git_sha | diff_hash, if a Fix was recorded
    report_db_identity: str      # run_uuid of the run-scoped report DB
    created_at: datetime
```

The RunManifest is the single source of truth for before/after equivalence. The equivalence check reads two manifests and compares fields directly (see [Fix & Retest](#fix--retest)); it never trusts client-supplied free text for equivalence.

### SQLite schema (tables, columns, keys, indexes)

```sql
CREATE TABLE outcome_contract (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 128),
    version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(name, version)
);

CREATE TABLE contract_condition (
    id TEXT PRIMARY KEY,
    contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
    observable_source TEXT NOT NULL,
    predicate_json TEXT NOT NULL,
    observation_window_ms INTEGER NOT NULL DEFAULT 5000,
    required INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX idx_condition_contract ON contract_condition(contract_id);

CREATE TABLE execution (
    id TEXT PRIMARY KEY,
    contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
    contract_version TEXT NOT NULL,          -- exactly one bound version
    scenario TEXT,
    implementation_version_label TEXT,
    change_reference TEXT,                    -- NULL unless a verified Fix
    start_ts TEXT,
    end_ts TEXT,
    is_fixture INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE execution_claim (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    reported_status TEXT NOT NULL,           -- success|failure|unknown|non_terminal
    detail_json TEXT NOT NULL,               -- allowlisted + redacted
    recorded_at TEXT NOT NULL
);
CREATE INDEX idx_claim_exec ON execution_claim(execution_id);

CREATE TABLE observation (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    condition_id TEXT REFERENCES contract_condition(id),
    source TEXT NOT NULL CHECK(length(source) > 0),
    observation_type TEXT NOT NULL           -- positive|provisional_negative|authoritative_negative|checker_error
        CHECK(observation_type IN ('positive','provisional_negative','authoritative_negative','checker_error')),
    capture_ts TEXT NOT NULL,                -- LOGICAL domain; window timing uses this
    -- logical ingestion marker (engine as-of boundary): monotonic seq + logical ts
    ingestion_seq INTEGER NOT NULL,          -- monotonic per-store; deterministic as-of order
    ingestion_ts TEXT NOT NULL,              -- LOGICAL ingestion time (Virtual_Clock now())
    audit_ts TEXT,                           -- wall-clock audit/display ONLY; never verdict logic
    is_fixture INTEGER NOT NULL DEFAULT 1,
    timestamp_trusted INTEGER NOT NULL DEFAULT 1,
    classification TEXT NOT NULL,            -- Recorded_Fact|Deterministic_Finding|Hypothesis|Unknown
    status TEXT NOT NULL DEFAULT 'active',   -- active|superseded|absent
    payload_json TEXT NOT NULL               -- allowlisted + redacted
);
CREATE INDEX idx_obs_exec ON observation(execution_id);
CREATE INDEX idx_obs_condition ON observation(condition_id);
CREATE INDEX idx_obs_capture ON observation(capture_ts);
CREATE INDEX idx_obs_ingestion_seq ON observation(ingestion_seq);

CREATE TABLE tool_invocation (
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
CREATE INDEX idx_tli_exec ON tool_invocation(execution_id);

CREATE TABLE verification_finding (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    condition_id TEXT REFERENCES contract_condition(id),  -- NULL for execution-scoped findings
    kind TEXT NOT NULL,                      -- support|evidence_gap|checker_error|conflict|untrusted_timestamp|conflicting_claims
    classification TEXT NOT NULL,
    note TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE INDEX idx_finding_exec ON verification_finding(execution_id);

-- evidence-gap findings reference ZERO observations; join table may be empty
CREATE TABLE finding_observation (
    finding_id TEXT NOT NULL REFERENCES verification_finding(id),
    observation_id TEXT NOT NULL REFERENCES observation(id),
    PRIMARY KEY (finding_id, observation_id)
);

CREATE TABLE outcome_verdict (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    verdict TEXT NOT NULL,                   -- VERIFIED|VIOLATION|PENDING|INCONCLUSIVE
    per_condition_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL                -- append-only history
);
CREATE INDEX idx_verdict_exec ON outcome_verdict(execution_id, recorded_at);

CREATE TABLE claim_alignment (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES execution(id),
    alignment TEXT NOT NULL,                 -- MATCH|OVERCLAIM|UNDERCLAIM|NOT_ASSESSABLE
    recorded_at TEXT NOT NULL                -- append-only history
);
CREATE INDEX idx_alignment_exec ON claim_alignment(execution_id, recorded_at);

CREATE TABLE fix (
    id TEXT PRIMARY KEY,
    execution_before_id TEXT NOT NULL REFERENCES execution(id),
    change_reference TEXT NOT NULL,
    change_reference_kind TEXT NOT NULL      -- git_sha|diff_hash
        CHECK(change_reference_kind IN ('git_sha','diff_hash')),
    -- server-verified; only verified_git proves a genuine development-time fix
    fix_evidence_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(fix_evidence_status IN ('verified_git','unverified'))
);

CREATE TABLE retest (
    id TEXT PRIMARY KEY,
    fix_id TEXT NOT NULL REFERENCES fix(id),
    execution_after_id TEXT NOT NULL REFERENCES execution(id),
    equivalence_ok INTEGER NOT NULL          -- task/contract/inputs/fault held constant
);

-- immutable per-execution manifest; written once, never updated
CREATE TABLE run_manifest (
    execution_id TEXT PRIMARY KEY REFERENCES execution(id),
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
```

Immutability of `run_manifest` is enforced at the repository layer (insert-only; no UPDATE path is exposed) and verified by a test asserting no code path mutates a manifest after insert.

Outcome_Contract definitions are stored in `outcome_contract`/`contract_condition`, strictly separate from `observation` and `execution_claim` (R1.6). The `outcome_verdict` and `claim_alignment` tables are append-only (multiple timestamped rows per execution) so the timeline can replay how a verdict evolved.

---

## Verdict Evaluation Algorithm

The engine evaluates in two explicit stages. Stage 1 resolves each required Contract_Condition to one per-condition result. Stage 2 aggregates those results into exactly one Outcome_Verdict using the precedence **VIOLATION > INCONCLUSIVE > PENDING > VERIFIED**. Claim_Alignment is derived afterward and never feeds the Outcome_Verdict.

### Stage 1 — per-condition evaluation

The engine iterates **Observation** records and branches on `observation_type` (the Observation discriminator), never on `Finding.kind`. Observations are **filtered first** so only admissible evidence reaches the decision logic. Evaluation is always performed *as of* a specific logical `(now, seq_cutoff)` (the evaluation time and the logical ingestion boundary) against the condition's `window_expiry = start + observation_window_ms` — all logical-domain values.

#### As-of evaluation filtering (evidence visibility at evaluation time)

An evaluation computed at a specific `evaluation_time = T` may only see evidence that **both occurred and was ingested** no later than `T`. **All four values below are LOGICAL (Virtual_Clock) domain**, so the comparisons stay valid even under the accelerated public clock; the wall-clock `audit_ts` is never consulted here:

- **Capture_Timestamp** (`capture_ts`, logical) — when the fact occurred/was captured at its source.
- **Logical ingestion marker** (`ingestion_seq` monotonic, with logical `ingestion_ts`) — the deterministic ingestion boundary at which the Evidence_Store admitted the record. This is **not** the wall-clock `audit_ts`.
- **evaluation_time** (`T`, logical) — the Virtual_Clock `now()` at which the engine computes this verdict; realized for as-of visibility as the pair `(T, seq_cutoff)`, where `seq_cutoff` is the highest `ingestion_seq` admitted as of this evaluation.
- **deadline** (`window_expiry`, logical) — the satisfaction horizon.

An Observation is **admissible for an evaluation performed at `(T, seq_cutoff)`** only if:

1. `capture_ts <= T` — it is not from the **future** (in logical time) relative to the evaluation; **and**
2. `ingestion_seq <= seq_cutoff` — it had actually been **ingested** (visible in the store) as of the evaluation, decided by the monotonic logical ingestion marker (never the wall-clock `audit_ts`); **and**
3. the existing trust/relevance/status filters hold: relevant `condition_id`, `status == "active"` (not superseded/absent — R5.11), and `timestamp_trusted` (untrusted timestamps excluded — R6.20).

**Satisfaction** additionally requires `capture_ts <= window_expiry` (a `positive` captured after the window never satisfies — R3.13, R6.19). The two horizons are independent: the `(T, seq_cutoff)` pair bounds *visibility* (what the engine could see at calculation time), while `window_expiry` bounds *satisfaction* (whether the fact occurred in time). An Observation can be visible (`ingestion_seq <= seq_cutoff`) yet non-satisfying (`capture_ts > window_expiry`), or in-window (`capture_ts <= window_expiry`) yet not-yet-visible at an earlier evaluation (`ingestion_seq > seq_cutoff`). Because `ingestion_seq` is monotonic and clock-independent, this visibility boundary is deterministic regardless of clock acceleration or ties in logical `ingestion_ts`.

```python
PerCondition = Literal["SATISFIED","VIOLATION","PENDING","INCONCLUSIVE"]

def admissible(o: Observation, cond: ContractCondition,
               now: datetime, seq_cutoff: int) -> bool:
    # as-of visibility + relevance + trustworthiness + active status filters.
    # ALL time comparisons are in the LOGICAL (Virtual_Clock) domain; the wall-clock
    # audit_ts is never consulted. Visibility uses the monotonic logical ingestion
    # marker (ingestion_seq), not audit_ts.
    return (
        o.capture_ts <= now                # not from the future (logical) vs evaluation_time
        and o.ingestion_seq <= seq_cutoff  # ingested/visible as of this evaluation (logical marker)
        and o.condition_id == cond.id      # relevant to this condition
        and o.status == "active"           # not superseded / not absent-flagged  (R5.11)
        and o.timestamp_trusted            # untrusted timestamps excluded          (R6.20)
    )

def evaluate_condition(cond: ContractCondition,
                       observations: list[Observation],
                       now: datetime,            # logical evaluation_time
                       seq_cutoff: int,          # logical ingestion boundary (as-of)
                       window_expiry: datetime) -> PerCondition:

    usable = [o for o in observations if admissible(o, cond, now, seq_cutoff)]

    # 0) observable source absent / state unobservable -> Unknown, behaves as "awaiting"
    if references_absent_source(cond):                      # R1.9, R1.10
        return PENDING if now < window_expiry else INCONCLUSIVE

    # 1) checker error for this condition -> INCONCLUSIVE, preserve observations
    if any(o.observation_type == "checker_error" for o in usable):   # R3.10
        record_finding(cond, kind="checker_error")
        return INCONCLUSIVE

    # Partition the remaining, admissible observations by what they assert.
    positives = [o for o in usable
                 if o.observation_type == "positive"
                 and o.capture_ts <= window_expiry]          # late positives dropped (R3.13, R6.19)
    authoritative_negs = [o for o in usable
                          if o.observation_type == "authoritative_negative"]
    # provisional_negative reads are intentionally NOT decisive on their own (R6.13)

    # 2) irreconcilable conflict: a trusted positive AND a trusted authoritative_negative
    #    that assert incompatible facts about the SAME logical moment -> INCONCLUSIVE
    #    BEFORE aggregation, never VIOLATION  (R3.11). A pair that merely reflects an
    #    allowed temporal transition (different logical times) is NOT a conflict.
    if positives and authoritative_negs and any(
        is_irreconcilable(p, n, cond)                        # same snapshot/time/source, both can't hold
        for p in positives for n in authoritative_negs
    ):
        clashing = [o for o in positives + authoritative_negs]
        record_finding(cond, kind="conflict", observation_ids=[o.id for o in clashing])
        return INCONCLUSIVE

    # 3) SATISFIED by a positive captured at/before expiry under the window contract
    #    ("postcondition observed true within the Observation_Window").
    #    A prior provisional_negative is NOT a conflict: a later valid positive at a
    #    LATER logical time is delayed consistency, an allowed transition.         (R6.14)
    if positives:
        record_finding(cond, kind="support", observation_ids=[o.id for o in positives])
        return SATISFIED                                     # terminal; never PENDING (R3.5, R3.16)

    # 4) VIOLATION requires a trusted authoritative_negative valid for the window.
    #    A failure merely to observe (only provisional_negative reads) is NOT a
    #    verified-negative.                                           (R2.9, R3.14, R6.15, R6.17)
    if authoritative_negs:
        record_finding(cond, kind="support", observation_ids=[o.id for o in authoritative_negs])
        return VIOLATION

    # 5) no decisive evidence: provisional reads and/or nothing yet.
    #    before deadline -> PENDING (may still satisfy via delayed consistency); after -> INCONCLUSIVE
    if now < window_expiry:                                  # R6.13 (provisional, not VIOLATION)
        return PENDING
    return INCONCLUSIVE                                       # R3.9, R6.16
```

Key rules encoded above:

- The engine branches on **`observation_type`** (an Observation field), fixing the prior bug of reading `kind` (a Finding field) off an Observation.
- A `provisional_negative` **followed by** a valid `positive` within the deadline resolves to **SATISFIED** (delayed consistency), not an artificial conflict — a provisional read is never placed in the conflict partition (R6.14).
- A trusted `positive` and a trusted `authoritative_negative` are a conflict **only when `is_irreconcilable()` holds** — i.e., they assert incompatible facts about the **same logical moment / same snapshot / same source-of-truth** such that both cannot be true. Two trustworthy observations at **different logical times** that reflect an allowed state transition are a **temporal change, not a conflict** (see below).

#### Temporal change versus irreconcilable conflict

Not every `(positive, authoritative_negative)` pair for a condition is a contradiction. The engine decides using three inputs:

1. **Condition semantics** — what the declared postcondition asserts and over what horizon (for the flagship MVP: "observed true via a valid `positive` within the declared Observation_Window").
2. **Logical observation time** — the `capture_ts` of each Observation (laboratory/logical time).
3. **Source / snapshot identity** — whether both readings are attributable to the **same** authoritative source-of-truth and the **same** logical snapshot/moment.

```python
def is_irreconcilable(p: Observation, n: Observation, cond: ContractCondition) -> bool:
    # A trusted positive and a trusted authoritative_negative conflict ONLY when they
    # describe the SAME logical moment / same snapshot / same source-of-truth yet assert
    # present vs absent -- both cannot be true. Readings at different logical times that
    # reflect an allowed transition (absent-then-present, present-then-absent) are a
    # temporal change, resolved by the condition's window contract, NOT a conflict.
    return (
        p.timestamp_trusted and n.timestamp_trusted
        and same_source_of_truth(p, n)        # same authoritative source
        and same_logical_snapshot(p, n, cond) # same logical moment / snapshot identity
    )
```

- **Same-snapshot clash → INCONCLUSIVE (preserved R3.11).** Two trustworthy readings with trusted timestamps attributable to the **same** logical snapshot/time and the **same** authoritative source, one asserting present and the other absent, cannot both hold → resolve that single condition to INCONCLUSIVE before aggregation, never VIOLATION, and record a `conflict` Verification_Finding referencing both.
- **Different-logical-times transition → resolved by the window contract.** Under the flagship contract, an earlier `provisional_negative` (absent) followed by a later in-window `positive` (present) is **delayed consistency → SATISFIED**; it is an allowed absent-then-present transition, never a conflict. This keeps "absence of evidence is not a verified negative" intact (R6.13, R6.17): the early absent read is provisional, and only a trusted terminal/authoritative negative establishes VIOLATION.
- **Persistence-at-deadline is a separate contract variant.** The default window contract is satisfied by *any* valid in-window `positive`. A stronger guarantee — "the postcondition must still hold **at the deadline**" (so a `positive` earlier + an `authoritative_negative` at the deadline would be a VIOLATION under that stronger contract rather than a SATISFIED-then-regressed outcome) — is a **separately declared condition variant**, not the default, and is tracked as an unresolved decision. Under the stronger variant the deadline read is the authoritative one; under the default variant an in-window positive satisfies regardless of a later regression, because the declared horizon is the window, not the instant of the deadline.
- A `checker_error` Observation yields INCONCLUSIVE and records a Finding; Observations already recorded are preserved (R3.10).
- A SATISFIED condition is **never** PENDING, even with an open window (R3.5, R3.16).
- A satisfying `positive` captured after expiry is filtered out and not counted (R3.13, R6.19).
- An untrusted-timestamp or non-`active` Observation is excluded by `admissible()` (R6.20, R5.11).
- A **future-dated** (`capture_ts > now`) or **not-yet-ingested** (`ingestion_seq > seq_cutoff`) Observation is excluded by `admissible()` for an evaluation performed at `(now, seq_cutoff)`; it becomes visible only at a later evaluation whose logical `evaluation_time` is at or after its `capture_ts` and whose `seq_cutoff` is at or above its `ingestion_seq`. The wall-clock `audit_ts` plays no part in this exclusion.
- Absence of a trusted authoritative negative after expiry → INCONCLUSIVE, never VIOLATION (R3.9, R6.16).

#### Per-condition decision table (observation_type set × window state)

| Admissible observation_type set for the condition | Window open (`now < expiry`) | Window expired |
|---|---|---|
| contains `checker_error` | INCONCLUSIVE | INCONCLUSIVE |
| `positive` (capture_ts ≤ expiry) **and** `authoritative_negative` about the **same logical snapshot / same source** (`is_irreconcilable` true) | INCONCLUSIVE (irreconcilable conflict) | INCONCLUSIVE (irreconcilable conflict) |
| earlier `provisional_negative` (or earlier `authoritative_negative` at a **different logical time**) **then** a later in-window `positive` (allowed temporal transition, not same-snapshot) | SATISFIED (delayed consistency) | SATISFIED (delayed consistency) |
| `positive` (capture_ts ≤ expiry), no same-snapshot authoritative_negative | SATISFIED | SATISFIED |
| only `positive` with capture_ts > expiry (late **capture**) | PENDING (late one not counted) | INCONCLUSIVE |
| in-window `positive` (capture_ts ≤ expiry) not yet visible (`ingestion_seq` > this evaluation's `seq_cutoff`) | PENDING (not yet admissible; counts in a later reassessment) | — (admissible once `seq_cutoff ≥ ingestion_seq`) |
| `authoritative_negative`, no valid positive | VIOLATION | VIOLATION |
| only `provisional_negative` (no authoritative_negative, no positive) | PENDING (provisional) | INCONCLUSIVE |
| empty (claim-only / nothing yet) | PENDING | INCONCLUSIVE |
| observable source absent / unobservable (Unknown) | PENDING | INCONCLUSIVE |

*Persistence-at-deadline variant (non-default):* under a separately declared "must still hold at the deadline" condition, a `positive` earlier + an `authoritative_negative` at the deadline resolves to **VIOLATION** (the deadline read is authoritative), rather than the default's SATISFIED-within-window. This variant is opt-in per condition, not the flagship default.

#### Critical-edge-case expectations (become the property/unit tests)

| # | Scenario | Expected per-condition result |
|---|---|---|
| (a) | `provisional_negative` at t0, then `positive` with capture_ts ≤ expiry | **SATISFIED** (delayed consistency, not conflict) |
| (b) | trusted `positive` and trusted `authoritative_negative` about the **same logical snapshot / same source** (`is_irreconcilable` true) | **INCONCLUSIVE** (irreconcilable conflict, never VIOLATION) |
| (b2) | earlier absent read then a later in-window `positive` at a **different logical time** (allowed transition, not same-snapshot) | **SATISFIED** (temporal change / delayed consistency, not a conflict) |
| (c) | any admissible `checker_error` | **INCONCLUSIVE** + checker_error Finding |
| (d) | only an Execution_Claim, no Observation | **PENDING** while open → **INCONCLUSIVE** after expiry (never VIOLATION/VERIFIED) |
| (e) | only a `positive` with capture_ts > expiry (late **capture**) | **not counted** → PENDING while open, INCONCLUSIVE after expiry |
| (f) | `positive` with `capture_ts <= window_expiry` but `ingestion_seq` **above** an earlier verdict's `seq_cutoff` (in-window, late **ingestion**) | earlier verdict row (computed as-of its own `(evaluation_time, seq_cutoff)`) is **preserved and immutable**; a later reassessment at a new evaluation whose `seq_cutoff >= ingestion_seq` **appends** a new history row that **counts** the positive and may reach **SATISFIED/VERIFIED** |

#### Point-in-time satisfaction and the persistence-horizon limitation

Satisfaction is assessed **as of the evaluation/deadline**, using Observations whose `capture_ts ≤ window_expiry`. The engine does **not** treat an old `positive` Observation as proof that the observed state persists indefinitely: a `positive` captured within the window establishes that the postcondition held **at that capture time, within the window**, and the Observation_Window is the declared assessment horizon. For the launch, "the state held within the window" is the contract; a stronger freshness rule (e.g. re-verifying a `positive` close to the deadline, or requiring the latest read before the deadline to be positive) is deliberately out of scope and tracked as an unresolved decision. This limitation is explicit so no reader mistakes a point-in-time positive for a durable guarantee.

### Stage 2 — overall aggregation

```text
aggregate(per_condition_results) -> Outcome_Verdict:
    required = results for required conditions only
    if any(r == VIOLATION for r in required):      return VIOLATION
    if any(r == INCONCLUSIVE for r in required):   return INCONCLUSIVE
    if any(r == PENDING for r in required):        return PENDING
    return VERIFIED        # every required condition SATISFIED
```

### Reproducing the worked examples (from requirements)

- VIOLATION + INCONCLUSIVE → **VIOLATION** (VIOLATION outranks INCONCLUSIVE). ✔
- INCONCLUSIVE + PENDING → **INCONCLUSIVE**. ✔
- PENDING + rest SATISFIED → **PENDING**. ✔
- All SATISFIED while one window still open → **VERIFIED** (satisfied no longer awaits). ✔
- Same-snapshot intra-condition conflict (→ INCONCLUSIVE for that condition) + a separate unambiguous VIOLATION → **VIOLATION** by precedence. ✔
- Earlier absent read + later in-window positive at a different logical time (temporal transition) → **SATISFIED**, not INCONCLUSIVE. ✔

### Per-condition lifecycle state machine

```mermaid
stateDiagram-v2
    [*] --> Awaiting
    Awaiting --> Pending: window open, no decisive obs
    Pending --> Satisfied: valid obs, capture_ts <= expiry
    Pending --> Violation: verified-negative OR terminal contradiction
    Pending --> ProvisionalAbsent: early absent-record obs (no terminal contradiction)
    ProvisionalAbsent --> Satisfied: delayed consistency within window
    ProvisionalAbsent --> Violation: authoritative negative at deadline / terminal contradiction
    ProvisionalAbsent --> Inconclusive: window expires, undeterminable
    Pending --> Inconclusive: window expires with no decisive obs
    Pending --> Inconclusive: checker error OR same-snapshot irreconcilable conflict
    Satisfied --> [*]
    Violation --> [*]
    Inconclusive --> [*]
```

### Execution-level Outcome_Verdict state machine

This models the **currently selected** verdict over appended history rows. Each transition **appends** a new immutable row; no row is ever rewritten. `PENDING` is non-final. A terminal row (`VERIFIED` / `VIOLATION` / `INCONCLUSIVE`-after-expiry) is final *as of its own evaluation*, but a later **reassessment** (triggered by late-ingested in-window evidence, a higher `seq_cutoff`) may append a new row that becomes the selected current verdict — without altering the earlier terminal row.

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> PENDING: Virtual_Clock tick, window still open (append)
    PENDING --> VERIFIED: all required SATISFIED (append)
    PENDING --> VIOLATION: any required VIOLATION (append)
    PENDING --> INCONCLUSIVE: window expired, any required INCONCLUSIVE and none VIOLATION (append)
    INCONCLUSIVE --> VERIFIED: reassessment — late-ingested in-window positive now visible (append; history preserved)
    note right of VERIFIED
        Terminal AS-OF its evaluation_time and never rewritten.
        "Current" = latest row by (evaluation_time, seq_cutoff, ULID).
    end note
    VERIFIED --> [*]
    VIOLATION --> [*]
    INCONCLUSIVE --> [*]
```

### Claim_Alignment derivation (after and independent of the Outcome_Verdict)

```mermaid
stateDiagram-v2
    [*] --> Classify
    Classify --> NOT_ASSESSABLE: reported status none / unrecognized /\n non-terminal / conflicting terminal
    Classify --> NOT_ASSESSABLE: verdict PENDING or INCONCLUSIVE
    Classify --> MATCH: success + VERIFIED
    Classify --> MATCH: failure + VIOLATION
    Classify --> OVERCLAIM: success + VIOLATION (Phantom_Success)
    Classify --> UNDERCLAIM: failure + VERIFIED
```

The engine computes Claim_Alignment strictly from the already-determined Outcome_Verdict plus the execution-level reported status. It never fabricates a claim; a missing, unrecognized, non-terminal, or conflicting-terminal status maps to NOT_ASSESSABLE, and conflicting terminal claims are recorded as a Verification_Finding (R4.9–R4.12). The reported status is never an input to the Outcome_Verdict (R4.8, R2.2).

### Flagship negative-observation semantics

These map directly onto the Observation `observation_type` discriminator: an early absent read is a `provisional_negative`, and a trusted terminal/deadline negative is an `authoritative_negative`.

- An **absent-record Observation before the deadline** (`provisional_negative`) is PROVISIONAL and never by itself a VIOLATION (R6.13).
- A **successful persistence check within the deadline** satisfies the condition even after an earlier provisional absent-record (delayed consistency, R6.14). This earlier-absent-then-later-present sequence is an **allowed temporal transition at different logical times**, not an irreconcilable conflict — it does not trigger `is_irreconcilable()` and does not yield INCONCLUSIVE.
- An **authoritative negative at the deadline** or a **terminal/irreversible contradiction at any time in the window** establishes VIOLATION (R6.15).
- An **undeterminable outcome after expiry** is INCONCLUSIVE (R6.16).
- A **failure to observe is never equated with a verified-negative** (R6.17); VIOLATION requires an authoritative negative check or a trusted terminal contradiction.
- A `(positive, authoritative_negative)` pair yields INCONCLUSIVE **only** when the two readings describe the **same logical snapshot / same source-of-truth** (`is_irreconcilable()` true); readings at different logical times are resolved by the window contract (SATISFIED under the default; VIOLATION only under the separately declared persistence-at-deadline variant).

### Virtual_Clock interface

```python
class VirtualClock(Protocol):
    def now(self) -> datetime: ...
    def advance(self, delta_ms: int) -> None: ...        # test/demo control
    def window_expiry(self, start: datetime, window_ms: int) -> datetime: ...
```

- Window expiry is computed from the condition's `start` plus `observation_window_ms` against `now()`.
- In tests and the deterministic demo, `advance()` drives expiry without real elapsed time.
- In a **local/offline live run**, a **real-time clock** implementation backs `now()` with wall-clock time and `advance()` is a no-op; the same evaluation code runs unchanged. Here five logical seconds of Observation_Window are five real seconds.
- In the **public bounded demo**, the Virtual_Clock runs in **accelerated laboratory time**: the scenario code and the independent committed-read checks are **genuine and really executed**, but logical window time is *advanced* rather than *waited out*, so the default five-logical-second Observation_Window elapses within a fraction of a wall-clock second. This is how a genuine run reaches a terminal verdict inside the ~3-second public wall-clock cap (see Public Deployment Strategy). Only the clock is accelerated; nothing about the executed code or the committed reads is simulated.
- Observation_Window timing always uses the **logical** Capture_Timestamp, never the logical ingestion marker and never the wall-clock `audit_ts` (R6.18). Capture_Timestamps, logical `ingestion_ts`, and the `seq_cutoff`/`ingestion_seq` as-of boundary on accelerated public runs are all in **logical (laboratory) time / logical order** from the Virtual_Clock, so the as-of and window comparisons remain internally consistent under either clock. The engine never compares a logical-domain value against the wall-clock `audit_ts`.

#### Deadline checker under the accelerated clock

The authoritative deadline verification is a genuine committed read; acceleration changes only *when* (in wall-clock terms) the deadline arrives:

1. The scenario's genuine tool execution and (on the corrected path) bounded retry run against the per-run SQLite report DB, each attempt recorded as a ToolInvocation with a logical-time `capture_ts`.
2. The engine **advances the Virtual_Clock to `window_expiry`** (or schedules expiry) instead of sleeping for real seconds.
3. At the deadline, the independent checker performs its **authoritative committed read** over a separate connection:
   - row **present** (committed within the window via delayed consistency) → a `positive` Observation with `capture_ts <= window_expiry` → **SATISFIED**;
   - row still **absent** at the deadline → an `authoritative_negative` Observation → **VIOLATION**;
   - checker unavailable/undeterminable after expiry → **INCONCLUSIVE**.
4. Because logical window time is advanced rather than waited out, the run reaches a **terminal verdict (VERIFIED / VIOLATION / INCONCLUSIVE) within the bounded ~3-second wall-clock runtime**.

### Verdict history and replay

`outcome_verdict` and `claim_alignment` are **append-only**. Each re-evaluation writes a new row stamped with the logical `evaluation_time` and the `seq_cutoff` it used (e.g., PENDING at t0, VIOLATION at t1). The timeline view and the optional Time_Warp replay read this history to show how a verdict evolved.

### Verdict lifecycle, finality, and current-verdict selection

**When a verdict is (re)calculated.** The engine computes a verdict in exactly two situations:

1. **On new evidence ingestion** — when a new Observation, Execution_Claim, or ToolInvocation for the Execution is written to the Evidence_Store (which advances the monotonic `ingestion_seq`).
2. **On a Virtual_Clock window-expiry evaluation** — when `now()` reaches or passes a required condition's `window_expiry`, so a condition can transition from PENDING to a terminal per-condition result.

Each calculation appends **one** new row to `outcome_verdict` (and, derived from it, one to `claim_alignment`), stamped with the logical `evaluation_time` and the `seq_cutoff` in force.

**Historical as-of finality vs permitted later reassessment.** Two notions of "final" must be kept distinct:

- **Historical as-of finality.** A recorded verdict row was final *as of its own* `(evaluation_time, seq_cutoff)` and is **never rewritten or deleted**. The terminal per-row states **VERIFIED, VIOLATION, INCONCLUSIVE** are final relative to the evidence visible at that evaluation; **PENDING is non-final** (it means the engine was still awaiting evidence within an open window at that evaluation). A terminal historical row remains immutable forever.
- **Permitted later evidence-based reassessment.** When late-ingested in-window evidence becomes visible (a higher `ingestion_seq`), the engine **appends a new row** at a later `evaluation_time` — a reassessment. This never mutates any prior row; it only adds history. So a terminal historical row (e.g. INCONCLUSIVE-after-expiry) may be **superseded in DISPLAY** by a later appended reassessment row (e.g. VERIFIED) **without altering history**.

**Selecting the current/displayed verdict.** The **current verdict** shown in the UI, REST API, CLI, and MCP is selected deterministically from the immutable history as:

> the `outcome_verdict` row with the **greatest logical `evaluation_time`**, tie-broken by the greatest **`seq_cutoff`**, then by the greatest row **ULID** (`vdt_<ulid>`).

The derived current `claim_alignment` is the row produced from that same selected verdict. The **full immutable history** always remains independently retrievable. Thus a reassessment changes only which row is *selected as current*; every earlier row stays byte-for-byte as recorded.

**The times and what each drives (logical domain).** Capture_Timestamp (logical; when the fact occurred) drives satisfaction/contradiction; the **logical ingestion marker** (`ingestion_seq`, with logical `ingestion_ts`) is the as-of visibility boundary; evaluation time (logical Virtual_Clock `now()`) stamps the history row and decides window open vs expired at that moment; deadline (window expiry, logical) is the satisfaction horizon and the point at/after which an absent-record committed read becomes an `authoritative_negative`. The wall-clock `audit_ts` is display/audit only and drives none of these.

**Evidence that arrives after a prior verdict was recorded.** History is **truthful, immutable, and append-only**: a late write never rewrites or deletes a prior row. Every prior row stays valid *as of its own* `(evaluation_time, seq_cutoff)` under as-of filtering — at that moment the late evidence was not yet ingested (`ingestion_seq > seq_cutoff`), so excluding it was correct, not a bug to be patched.

Two distinct "late" cases must be separated by **capture-versus-ingestion timing** (both in the logical domain):

- **Late ingestion of in-window evidence** (`capture_ts <= window_expiry`, but `ingestion_seq` is above an earlier verdict's `seq_cutoff`). The earlier verdict (e.g., PENDING or INCONCLUSIVE) was correct as-of its evaluation because the Observation was not yet visible. It is **preserved and immutable**. When the evidence becomes visible, a **subsequent re-evaluation** at a new evaluation whose `seq_cutoff >= ingestion_seq` **appends** a new history row — a *reassessment*, explicitly distinct from rewriting the earlier row. Because `capture_ts` was within the window, this in-window positive **CAN count toward satisfaction** in the reassessment and may move the per-condition result to SATISFIED and the Outcome_Verdict to VERIFIED — becoming the newly selected *current* verdict while the earlier row remains in history. The appended row's as-of visibility now includes the Observation; the earlier row's does not.
- **Late capture after expiry** (`capture_ts > window_expiry`). This is a genuinely late *fact* and is **never counted for satisfaction** (R3.13, R6.19), regardless of ingestion timing: it cannot flip a recorded terminal verdict to VERIFIED, and it cannot make a VERIFIED current verdict regress. It is still **recorded as an Observation** (with its true post-expiry `capture_ts`), and the engine **may append** a new verdict-history row and a Verification_Finding noting the late evidence, but satisfaction does not change.

The distinction is strictly capture-vs-ingestion: an **in-window-but-late-ingested** positive counts in a later reassessment, while a **late-captured** positive never counts. Both leave every prior row untouched.

This keeps the recorded history an honest audit trail: readers can always see both the verdict that was in force at each evaluation (under the evidence visible then) and the single deterministically selected *current* verdict, plus any evidence that arrived — in time to change the fact, or too late — afterward.

---

## Fault Lab Design and Isolation

### The Phantom_Success Scenario

A local SQLite-backed report-persistence workflow with a controlled transient first-write failure.

**Buggy implementation.** Attempts the first write, the injected fault fails it, the code swallows the error and returns `success` without retry or independent verification. No committed row exists → independent check observes absence → Outcome_Verdict VIOLATION, Claim_Alignment OVERCLAIM (R6.2).

**Corrected implementation.** Wraps the write in a **bounded retry policy** (explicit max attempts, e.g. 3; fixed/backoff delay driven by the Virtual_Clock), performs an **independent persistence verification**, and returns `success` only when every declared Contract_Condition is satisfied (R6.3). On the corrected path the retry commits the row within the Observation_Window, so the checker observes presence.

```mermaid
sequenceDiagram
    participant S as Scenario_Runner
    participant Fault as Seeded Fault Injector
    participant DB as Isolated SQLite report store
    participant CK as Independent Checker

    Note over S,DB: Corrected path
    S->>Fault: attempt 1
    Fault-->>S: inject transient failure (seeded)
    S->>DB: retry attempt 2 (commit)
    DB-->>S: committed
    S->>CK: independent verification
    CK->>DB: committed read (separate connection)
    DB-->>CK: row present
    S->>S: report success only if conditions satisfied
```

### Determinism and isolation

- **Seeded fault injection.** The transient fault is driven by a fixed seed so repeated runs with the same configuration inject identical fault effects and produce identical claim status and condition results (R6.5, R6.8).
- **Isolation.** Each run uses a dedicated temporary (file or in-memory) SQLite report store. No reads/writes against production systems, external network endpoints, or shared persistent stores (R6.4).
- **Fixture tagging.** Every Scenario-produced record is tagged `is_fixture=1`, distinguishing it from real-world production Observations (R6.9, R11.7).
- **Real executed code.** Claims and Observations derive from the executed Scenario code path, never from prewritten static JSON (R6.7).
- **Fault toggle off.** With injection disabled, the Scenario produces its non-faulty outcome with no injected effects (R6.10).
- **Truthful failure.** An unresolved fault yields a truthful failure report and is never labeled VERIFIED (R6.11). A run that cannot complete in its isolated environment is recorded as failed and never emits a VERIFIED verdict (R6.12).

### Fix & Retest

```mermaid
graph LR
    Before["Before Execution<br/>(buggy impl, VIOLATION)"] --> Fix["Fix<br/>(change_reference: Git SHA / diff hash)"]
    Fix --> After["After Execution<br/>(corrected impl, VERIFIED)"]
    Before -. same task/contract/inputs/fault .-> After
    Before -. isolated reset state (no leak) .-> After
```

- **Reset-state isolation.** Before and after runs use fresh isolated per-run SQLite report DBs (distinct `report_db_identity`) and a cleared evidence scope so before-run artifacts and Observations cannot make the after run pass (R8.11).
- **Held constant.** Task definition, Outcome_Contract version + verification semantics, logical inputs, and fault-injection configuration are identical across runs; only Implementation_Version may differ (R8.1, R8.2, R8.7).
- **Comparison vs proven-fix are two distinct request modes.** `/fix-retest` serves two intents, selected by the optional `prove_fix` request flag:
  - **Plain comparison (`prove_fix = false`, default).** A valid before/after comparison of two already-recorded, equivalent executions **always succeeds (HTTP 200)** and returns the comparison body, regardless of whether Git evidence exists. Merely lacking Git evidence is **never** an error for a plain comparison; the result simply carries `fix_evidence_status = unverified` with the appropriate `fix_case` (`existing_impls_compared`, `recorded_historical`, or `reexecution_no_new_fix`).
  - **Proven-fix verification (`prove_fix = true`).** The caller explicitly asks the server to certify a genuine development-time Git fix. This succeeds as `verified_git` only when the proof guard below holds.
- **Server-verifiable change reference required for a PROVEN fix.** A genuine development-time Fix requires a **server-verifiable** source reference. A difference between two `source_digest` values proves two source *versions* differ, but **not by itself** that a developer made a change **between** the two executions — and a client-supplied label or arbitrary Git SHA is never trusted as such. For `fix_evidence_status = verified_git` the server requires **both** (a) a **real source difference** (`before.source_digest != after.source_digest`) **and** (b) an independently **server-confirmed** Git relationship (the server resolves the claimed commit/diff in a readable repository and confirms the before→after relationship). If the source digests are **identical**, the result can **never** be `verified_git` — it is `reexecution_no_new_fix` / `unverified`. Anything short of the proof guard (identical digests, label only, unresolvable SHA, no repo access) is `fix_evidence_status = unverified`, never presented as a proven genuine fix (R8.3, R8.5, R8.12, R8.13).
- **Chosen behavior when proof is requested but unverifiable.** When `prove_fix = true` but the proof guard fails, HauntGraph uses a **single consistent behavior: return HTTP 200 with the comparison body, `fix_evidence_status = unverified`, and `proof_requested_but_unverified = true`.** It does not raise an error for this case — the comparison itself is still valid data; only the proof claim is declined and clearly flagged.
- **Retest VERIFIED gate.** A Retest is VERIFIED only if it recorded a start timestamp, an end timestamp, and at least one Observation, and every required Contract_Condition evaluated to satisfied; otherwise INCONCLUSIVE (R8.4, R8.6).

#### Manifest-based equivalence check (computed from stored data, not client text)

Equivalence is computed by reading the two **RunManifest** rows (before and after) from the Evidence_Store and comparing recorded fields directly. The client never supplies equivalence as free text.

```python
def check_equivalence(before: RunManifest, after: RunManifest) -> EquivalenceResult:
    compared = {
        "task_identity":        before.task_identity        == after.task_identity,
        "contract_id":          before.contract_id          == after.contract_id,
        "contract_version":     before.contract_version     == after.contract_version,
        "logical_input_digest": before.logical_input_digest == after.logical_input_digest,
        "fault_config_digest":  before.fault_config_digest  == after.fault_config_digest,
        "fault_seed":           before.fault_seed           == after.fault_seed,
    }
    equivalent = all(compared.values())        # Implementation_Version / source_digest MAY differ
    return EquivalenceResult(equivalent=equivalent, field_matches=compared)
```

Equivalence holds **iff** task identity, contract id, contract version (and thus verification semantics), logical-input digest, and fault-config digest + seed all match; `implementation_version_label` and `source_digest` are explicitly **excluded** from the equivalence set and may differ (that is the whole point of a Fix). The exact fields compared and their individual pass/fail are returned so the UI can show *why* a comparison is not equivalent.

**Server-side fix-evidence verification (not client free-text).** Equivalence (above) and a `source_digest` difference are necessary but **not sufficient** to call something a genuine development-time fix. A separate server-side step independently verifies the Git relationship the client claims, and computes `fix_evidence_status` from that verification — never from a client-supplied label or hash alone:

```python
def verify_fix_evidence(before: RunManifest, after: RunManifest,
                        claimed_ref: str | None,
                        repo: ReadableRepo | None) -> FixEvidence:
    # A source_digest difference proves two VERSIONS differ, not that a developer
    # changed code BETWEEN these runs. Proof requires BOTH a real source difference
    # AND a server-confirmed Git relationship.
    source_changed = before.source_digest != after.source_digest

    # GUARD: identical source digests short-circuit to NOT-PROVEN. A proven fix is
    # impossible without a real source difference, regardless of any client-supplied
    # label/SHA. This is a same-impl rerun.
    if not source_changed:
        return FixEvidence(status="unverified",
                           change_reference=claimed_ref,
                           source_changed=False)

    # verified_git requires (a) source_changed (guaranteed true here) AND
    # (b) an independently server-confirmed before -> after Git relationship.
    if (claimed_ref and repo is not None
            and repo.resolves(claimed_ref)
            and repo.confirms_relationship(before.source_digest,
                                           after.source_digest,
                                           claimed_ref)):
        return FixEvidence(status="verified_git",        # the ONLY proven-fix status
                           change_reference=claimed_ref,
                           source_changed=True)
    # source differs but label-only, unresolvable SHA, or no repo access -> unverified
    return FixEvidence(status="unverified",
                       change_reference=claimed_ref,
                       source_changed=True)
```

`fix_evidence_status == "verified_git"` is the sole status presented as a proven genuine fix (case 1), and it is reachable **only** when the two source digests genuinely differ **and** the Git relationship is server-confirmed. Identical source digests can never be `verified_git` — the guard short-circuits them to `unverified` (a `reexecution_no_new_fix` same-impl rerun). Any `unverified` result is surfaced honestly as a comparison of existing/stored implementations or a same-impl rerun; it is a valid comparison, not an error.

#### Four Fix cases, recorded and presented distinctly

A `source_digest` difference alone proves only that two *versions* differ; it does not prove a developer changed code *between* the two runs. Proof of a genuine development-time fix requires **server-verifiable Git evidence** (`fix_evidence_status = verified_git`). The four cases are recorded and presented distinctly:

| Case | Detection | `fix_evidence_status` | Recorded / presented as |
|---|---|---|---|
| (1) **Development-time source fix with verifiable Git evidence** | equivalence holds, `before.source_digest != after.source_digest`, **and** the server resolves the claimed commit/diff in a readable repository and confirms the before→after source relationship | `verified_git` | the **only** case presented as a **proven genuine fix**; before/after verdicts and the server-confirmed change both shown |
| (2) **Public comparison of two already-committed implementations** (buggy vs corrected, both pre-existing) | equivalence holds, `before.source_digest != after.source_digest`, **no** server-verified commit/diff between the runs (both impls pre-exist) | `unverified` | a valid comparison **labeled as comparing existing implementations**, explicitly **not** a live code edit |
| (3) **Historical recorded before/after** | both executions are stored prior runs (no live run) | `unverified` | a **recorded/stored comparison**, labeled as historical replay, never a live run or live source edit |
| (4) **Rerun of the same implementation** (no source difference) | equivalence holds **and** `before.source_digest == after.source_digest` | `unverified` | **"no new Fix"** — a valid *retest of the same implementation*, clearly labeled as re-execution |

Only case (1) is presented as a proven genuine fix. A manual version **label**, or an arbitrary client-supplied Git SHA the server cannot resolve into a confirmed before→after relationship, yields `unverified`; such a result is **not an error** for a plain comparison — the body is still returned (HTTP 200) with `fix_evidence_status = unverified` and the appropriate `fix_case`, and only a *proven-fix claim* about it is declined (never presented as a proven fix) (R8.5, R8.13). The phrase "no Fix recorded" describes the proof status of the comparison, not a failure of the request.

**No autonomous code modification.** The design explicitly does **not** claim that any UI action edits source code. A genuine Fix (case 1) is a source change performed by a developer during development, recorded in the manifest, and **independently confirmed by the server against a readable repository**. The public demo (see Public Deployment Strategy) presents **either** a recorded historical before/after (case 3), re-executes already-committed buggy vs corrected implementations (case 2), or reruns the same implementation (case 4) — it **never performs autonomous code modification** and never fabricates `verified_git` status.

**Before/after comparison data model.**

```python
class EquivalenceResult(BaseModel):
    equivalent: bool
    field_matches: dict[str, bool]   # per-field pass/fail

FixEvidenceStatus = Literal["verified_git", "unverified"]

class FixEvidence(BaseModel):
    status: FixEvidenceStatus        # only verified_git is a proven genuine fix
    change_reference: str | None     # claimed Git commit SHA or diff hash
    source_changed: bool             # before.source_digest != after.source_digest
    # verified_git requires BOTH source_changed AND a server-confirmed before -> after
    # Git relationship; identical digests or label/hash alone -> unverified

FixCase = Literal["genuine_source_change_verified_git",   # case 1 (only proven fix)
                  "existing_impls_compared",              # case 2 (committed vs committed)
                  "recorded_historical",                  # case 3
                  "reexecution_no_new_fix"]               # case 4 (same-impl rerun)

class FixRetestRequest(BaseModel):
    before_execution_id: str
    after_execution_id: str
    claimed_change_reference: str | None = None
    prove_fix: bool = False          # False -> plain comparison; True -> request verified_git proof

class FixRetestComparison(BaseModel):
    before_execution_id: str
    after_execution_id: str
    before_verdict: str          # may be VIOLATION or INCONCLUSIVE
    after_verdict: str
    before_impl: ImplementationVersion
    after_impl: ImplementationVersion
    change_reference: str | None # None / unverified -> proof status "no Fix recorded"
    fix_evidence_status: FixEvidenceStatus   # verified_git | unverified (server-computed); always present
    fix_case: FixCase                        # server-computed; always present
    proof_requested_but_unverified: bool = False  # True iff prove_fix was set but guard failed
    source_changed: bool         # before.source_digest != after.source_digest
    equivalence: EquivalenceResult   # computed from stored manifests
    equivalence_ok: bool             # mirror of equivalence.equivalent; always present
    before_evidence_ids: list[str]
    after_evidence_ids: list[str]
```

`fix_case`, `fix_evidence_status`, `equivalence_ok`, and `proof_requested_but_unverified` are all derived server-side from stored manifests plus the server-side Git verification — never from client free-text. Only `genuine_source_change_verified_git` (with `fix_evidence_status == "verified_git"`) is presented as a proven genuine fix. Case (2) `existing_impls_compared` is the committed-vs-committed comparison that **succeeds as a plain comparison** with `fix_evidence_status = unverified`.

The comparison is performed even when the before verdict is INCONCLUSIVE rather than VIOLATION (R8.9), and the Phantom_Success comparison preserves the same fault injection across both runs (R8.10, enforced by equal `fault_config_digest` + `fault_seed`).

---

## Error Handling

HauntGraph treats errors and gaps as first-class, recorded evidence rather than silent failures. The guiding rule is that an error or absence never masquerades as a confirmed outcome.

| Error / gap | Handling | Surfaced as | Requirement |
|---|---|---|---|
| Empty Outcome_Contract (zero conditions) | Reject; leave Evidence_Store unchanged | 400 with "at least one Contract_Condition required" | R1.4 |
| Non-measurable Contract_Condition | Reject; leave store unchanged | 400 identifying the non-measurable condition | R1.5 |
| Execution not bound to exactly one contract version | Reject evaluation | 400 "must bind to exactly one Outcome_Contract version" | R1.8 |
| Observable source absent / state unobservable | Record condition as Unknown, never satisfied | Unknown per-condition result + evidence-gap Finding | R1.9, R1.10, R5.9 |
| Evidence checker error | Per-condition result INCONCLUSIVE; preserve prior Observations | Verification_Finding (`checker_error`) | R3.10 |
| Irreconcilable intra-condition conflict | Resolve that condition to INCONCLUSIVE before aggregation | Verification_Finding (`conflict`) | R3.11 |
| Required Observation absent at expiry | INCONCLUSIVE, never VIOLATION | per-condition INCONCLUSIVE | R3.9, R6.16 |
| Satisfying Observation after window expiry | Not counted | ignored for satisfaction | R3.13, R6.19 |
| Untrusted timestamp | Excluded from satisfy/contradict | Verification_Finding (`untrusted_timestamp`) | R6.20 |
| Timestamp-less imported Observation | Reject; not stored as Recorded_Fact | Verification_Finding (missing timestamp) | R5.12 |
| Conflicting terminal Execution_Claims | Claim_Alignment NOT_ASSESSABLE; no fabrication | Verification_Finding (`conflicting_claims`) | R4.11, R4.12 |
| Finding references a deleted/superseded Observation | Retain the reference; indicate superseded/absent | status flag on reference | R5.11 |
| Isolated environment unavailable at run time | Record run as failed; never emit VERIFIED | failure indication + stored failed run | R6.12 |
| Scenario run cannot complete | Record failed; surface not-completed | 409 / failure indication | R6.12 |
| Fix/Retest: unknown or missing before/after execution id, or malformed request | Reject; leave store unchanged | 404 unknown execution id / 400 malformed request | R8 |
| Fix/Retest: before/after manifests **not equivalent** (task/contract/inputs/fault differ) | Mark "not equivalent"; do not present as valid before/after proof | 409 "not equivalent" | R8.7 |
| Fix/Retest **plain comparison** (`prove_fix=false`) with no Git evidence — same-impl rerun, committed-vs-committed, or historical | **Succeed**; return comparison body with `fix_evidence_status = unverified`, matching `fix_case`, `equivalence_ok=true`; lacking Git evidence is **not** an error | **200** comparison (`unverified`) | R8.5, R8.9, R8.13 |
| Fix/Retest **proof requested** (`prove_fix=true`) but proof guard fails (identical digests, label-only, unresolvable SHA, or no repo access) | Decline the proof, not the comparison: return the comparison with `fix_evidence_status = unverified` and `proof_requested_but_unverified = true` | **200** comparison (`unverified`, proof declined) | R8.3, R8.5, R8.12, R8.13 |
| User artifact supplied with no Execution_Claim | Compute Outcome_Verdict from independent check; Claim_Alignment NOT_ASSESSABLE (no fabrication) | verdict + NOT_ASSESSABLE | R4.9, R9.8 |
| Retest missing start/end/observation | INCONCLUSIVE; not reported successful | per-run INCONCLUSIVE | R8.6 |
| CLI: unsupported Execution / missing contract | Non-zero exit; error message; no verdict | stderr + exit code | R9.3, R9.4 |
| CLI: missing / oversized / out-of-scope artifact | Safe rejection; non-zero exit; no verdict (no read on out-of-scope) | stderr + exit code | R9.10, R9.11, R9.12 |
| MCP: mutation attempt | Reject; store unchanged | read-only error result | R10.4 |
| MCP: unknown identifier | Explicit empty result; no fabrication | empty result | R10.6 |
| Public demo: arbitrary path/code/unbounded/fault request | Reject or bound; never execute outside the fixed set | rejection / bounded run | R11.15 |
| Observation payload with non-allowlisted or sensitive fields | Drop non-allowlisted; redact sensitive before write | redacted stored payload | R11.2, R11.3, R11.4 |

Errors are recorded as Verification_Findings with an appropriate `kind` and Evidence_Classification, so an investigator can always trace why a verdict is INCONCLUSIVE rather than VERIFIED or VIOLATION. Absence of evidence is surfaced as PENDING (open window) or INCONCLUSIVE (expired), never as VIOLATION.

---

## API and MCP Interface Contracts

### REST API contract

| Method | Path | Request (Pydantic) | Response | Errors | Requirement |
|---|---|---|---|---|---|
| POST | `/contracts` | `OutcomeContractCreate` | `OutcomeContract` | 400 empty conditions; 400 non-measurable condition | R1.3, R1.4, R1.5 |
| GET | `/contracts/{id}` | — | `OutcomeContract` | 404 missing | R1 |
| GET | `/contracts?name=` | — | `[OutcomeContract]` | — | R1.7 |
| POST | `/scenarios/{name}/run` | `ScenarioRunRequest{impl: buggy\|corrected, fault: on\|off, seed}` | `ExecutionRef` | 409 isolated env unavailable | R6 |
| GET | `/executions/{id}` | — | `ExecutionDetail` | 404 missing | R6, R7 |
| GET | `/executions/{id}/evidence` | — | `{claims, observations, tool_invocations, findings}` | 404 missing | R5, R7 |
| GET | `/executions/{id}/manifest` | — | `RunManifest` | 404 missing | R8 |
| GET | `/executions/{id}/verdict` | — | `{current: {outcome_verdict, claim_alignment, evaluation_time, seq_cutoff}, history: [...]}` — `current` is the latest selected row, `history` the full immutable append-only list | 400 ambiguous version binding; 404 missing | R1.8, R2, R3, R4 |
| GET | `/executions/{id}/graph` | — | `{nodes, edges}` (Execution, Execution_Claim, Observation, ToolInvocation, Verification_Finding nodes; each maps to a stored record) | 404 missing | R7.2 |
| GET | `/executions/{id}/events` | — | `[event ordered by capture_ts asc]` | 404 missing | R7.8 |
| POST | `/fix-retest` | `FixRetestRequest{before_execution_id, after_execution_id, claimed_change_reference?, prove_fix=false}` | `FixRetestComparison` (always incl. `fix_evidence_status`, `fix_case`, `equivalence_ok`, `proof_requested_but_unverified`) | 404 unknown execution id; 400 malformed request; 409 not equivalent (a plain comparison lacking Git evidence is **200**, not an error) | R8 |
| GET | `/fix-retest/{id}` | — | `FixRetestComparison` | 404 missing | R8.8 |

Validation rejections leave the Evidence_Store unchanged and return a message identifying the problem: empty Outcome_Contract (R1.4), non-measurable Contract_Condition (R1.5), and an Execution that fails to bind to exactly one Outcome_Contract version (R1.8).

`POST /fix-retest` takes two already-recorded execution ids, an optional claimed Git change reference, and an optional `prove_fix` flag (default `false`). The server reads both RunManifests from the Evidence_Store and computes `EquivalenceResult`/`equivalence_ok`, `source_changed`, `fix_case`, and `fix_evidence_status` from stored manifest data **and its own server-side Git verification** (resolving the claimed commit/diff against a readable repository) — never from client free-text. Error behavior is reserved strictly for: **404** unknown/missing execution id, **400** malformed request, and **409 not equivalent** when the manifest equivalence check fails. A **plain comparison** (`prove_fix=false`) of two equivalent, already-recorded executions **always returns 200** with the comparison body, carrying `fix_evidence_status = unverified` and the matching `fix_case` when there is no Git proof — lacking Git evidence is never an error. When `prove_fix=true` but the proof guard fails, the server uses the single chosen behavior: **return 200** with `fix_evidence_status = unverified` and `proof_requested_but_unverified = true` (the comparison is valid; only the proof claim is declined). Only a `fix_evidence_status` of `verified_git` — which requires both a real source-digest difference and a server-confirmed Git relationship — is surfaced as a proven genuine development-time fix.

### MCP_Server contract (strictly read-only)

| Tool | Input | Output | Unknown ID behavior |
|---|---|---|---|
| `list_executions` | filters (optional) | `[ExecutionSummary]` | empty list |
| `get_execution_evidence` | `execution_id` | `{claims, observations, tool_invocations, findings}` | explicit empty result |
| `get_verdict` | `execution_id` | `{current: {outcome_verdict, claim_alignment}, history: [...]}` (current = latest selected row; history = full immutable list) | explicit empty result |
| `get_findings` | `execution_id` | `[VerificationFinding]` | explicit empty result |
| `get_fix_retest_comparison` | `fix_retest_id` | `FixRetestComparison` | explicit empty result |

- Every tool **reads** from the Evidence_Store only. No tool can create, modify, or delete a record; any attempted mutation is rejected with a read-only error and leaves data unchanged (R10.2, R10.3, R10.4).
- Returned record identifiers match the stable identifiers stored in the Evidence_Store (R10.5).
- An unknown Execution or identifier returns an explicit empty result, never fabricated evidence (R10.6).
- **Current-verdict selection (shared by REST, MCP, CLI, and UI).** Both `GET /executions/{id}/verdict` and MCP `get_verdict` return the **current** verdict alongside the full immutable `history`. The *current* verdict is selected deterministically as the `outcome_verdict` row with the greatest logical `evaluation_time`, tie-broken by greatest `seq_cutoff`, then greatest row ULID; its derived `claim_alignment` is the current alignment. The history is append-only and no row is ever mutated, so a later reassessment changes only which row is selected as current, not any recorded row.
- **Read-only is the only shipped mode.** No write-capable tool exists in the initial release. Kiro consumes these tools to retrieve actual Phantom_Success evidence and verdicts during the recorded MCP demonstration.

---

## Frontend Interaction and Visual Design Architecture

### Component architecture (React + TypeScript + React Flow)

```mermaid
graph TB
    App["InvestigationApp"]
    App --> ExecList["ExecutionList"]
    App --> Compare["ComparisonPanels<br/>Reported_State | Verified_Outcome"]
    App --> Graph["EvidenceGraph (React Flow)"]
    App --> Spectral["SpectralViewToggle + Overlay"]
    App --> Inspect["EvidenceInspectionPanel"]
    App --> Timeline["EventTimeline (capture_ts asc)"]
    Graph --> Node["EvidenceNode<br/>(Execution | Claim | Observation |<br/>ToolInvocation | Finding)"]
    Graph --> Edge["ReferenceEdge (labeled)"]
```

- **Comparison panels** show Reported_State and Verified_Outcome in two clearly separated, source-labeled panels (R7.1).
- **Evidence graph** renders each Execution, Execution_Claim, Observation, **ToolInvocation**, and Verification_Finding as a distinct node and each reference as a labeled edge; every node/edge maps to a stored record (R7.2). ToolInvocation nodes connect the Execution to the attempt that produced the self-reported claim, so retries and rollbacks are visible without inventing relationships.
- **Evidence inspection panel** shows the Observations and Contract_Conditions referenced by a selected Verification_Finding (R7.7) and the Evidence_Classification label adjacent to each displayed item (R7.9).
- **Event timeline** positions each Observation/ToolInvocation/event by Capture_Timestamp in ascending order (R7.8), with a deterministic tie-break described below.

#### Timeline ordering strategy

Events (Observations, ToolInvocations, and recorded verdict-history rows) are ordered by:

1. **Primary:** `capture_ts` ascending.
2. **Tie-break:** the type-prefixed ULID `id` ascending (creation order), giving a stable, deterministic order when two events share a Capture_Timestamp.

Observations with untrusted or late timestamps are **shown but clearly flagged** (a distinct marker) and are never allowed to reorder trusted events ahead of their evidentiary meaning — a late `positive` appears at its true (post-deadline) position and is marked as not counted. This is a simple deterministic ordering, not an event bus.
- **Empty state.** With no evidence for a selected Execution, show an explicit empty-state message and no inferred Verified_Outcome (R7.11). A PENDING verdict with an open window shows PENDING, not passed/failed (R7.12).

### Spectral_View — three distinct presentations

| Claim_Alignment | Presentation | Backing |
|---|---|---|
| OVERCLAIM / UNDERCLAIM | Evidence-backed mismatch highlight with inspectable supporting Contract_Conditions, Observations, nodes, edges, Findings; labeled OVERCLAIM or UNDERCLAIM | stored verdict + alignment + evidence relationships (R7.3) |
| MATCH | Explicit "no verified claim/outcome mismatch" indication; nothing highlighted as contradiction | stored verdict + alignment (R7.4) |
| NOT_ASSESSABLE | Distinct "insufficient or pending verification" indication; neither a confirmed match nor a contradiction | stored verdict + alignment (R7.5) |

The Spectral_View derives entirely from the stored Outcome_Verdict and Claim_Alignment and from stored evidence relationships; it never conveys state by a color/label change alone without revealing the backing nodes, edges, and Verification_Findings (R7.6).

### State management and data flow

- Data fetching via a typed API client; React Query (or equivalent) caches `/executions/{id}` sub-resources.
- Graph data is derived from `/executions/{id}/graph`, whose nodes/edges are a direct projection of stored records, so the UI never invents relationships.
- Spectral overlay state is a pure function of the fetched `verdict` + `alignment` + `graph`.

### Functional haunted metaphor

The Halloween layer improves investigation rather than decorating it. Each visual element binds to a real verification state and changes with it (R7.10).

| Visual element | Bound verification state |
|---|---|
| Phantom/ghost overlay | the claimed-but-unverified Reported_State ghosted over observed reality in Spectral_View (OVERCLAIM) |
| Haunting intensity | Outcome_Verdict severity (VERIFIED calm → VIOLATION intense) |
| Spectral highlight on a node/edge | the exact failing Contract_Condition and its backing Observation/Finding |
| Fading/translucent node | an Observation marked superseded or absent |
| Dim "fog" state | NOT_ASSESSABLE (insufficient/pending), visually distinct from a confirmed match |
| Flickering/repeated apparition | a ToolInvocation attempt that rolled back or failed, before a committed attempt |
| Pulsing "seance" marker on the timeline | a `provisional_negative` read awaiting resolution within the open window |

### Visual Design Specification (Costume Contest)

The haunted lens is a **verification instrument**, not decoration. Every visual choice must make a verification state faster to read; a generic monitoring dashboard with ghost icons sprinkled on top is an explicit anti-pattern (see the warning below).

**Layout hierarchy (what dominates each screen).**

- The **contradiction** is the hero. When an Execution is an OVERCLAIM, the Reported_State vs Verified_Outcome split and the Spectral overlay dominate the viewport; everything else is secondary.
- A persistent left rail lists Executions (with a clear **live run** vs **recorded replay** badge, and, on an accelerated public live run, a **"laboratory time, accelerated"** indicator so timing is never misread as real seconds). The center is the evidence graph / comparison. The right rail is the inspection panel for a selected node/finding. A bottom track is the Capture_Timestamp timeline.
- One primary action per screen (e.g. "Reveal Spectral_View", "Run Fix & Retest").

**Visual language (high-level direction).**

- Palette: a dark, muted base (near-black/deep indigo) so the *claimed-but-unverified* ghost layer reads as luminous overlay; a restrained accent set bound to verdict severity — calm teal/green for VERIFIED, amber for PENDING/NOT_ASSESSABLE fog, vivid spectral magenta/violet for OVERCLAIM mismatch, deep red for VIOLATION.
- Typography: one humanist sans for UI/labels, one monospace for identifiers, payloads, and timestamps so evidence reads as evidence. Theming is expressed through color, motion, and iconography — never by hiding data.
- Color is never the sole carrier of meaning (see accessibility): every state also carries a text label and a shape/marker.

**Evidence visibility.** Nodes, edges, and findings stay inspectable at every step: selecting any ghostly element opens the backing stored record(s) in the inspection panel. The Spectral overlay is a *lens over the real graph*, not a separate illustration.

### Interaction Storyboard

A short ordered sequence that communicates the story in five beats:

```mermaid
graph LR
    S1["1. Reported Success<br/>agent says status=success<br/>(green claim badge)"]
    S2["2. Contradictory Verified Outcome<br/>engine shows VIOLATION<br/>(red verdict, claim vs outcome split)"]
    S3["3. Spectral_View<br/>ghost of the claim overlays<br/>observed absence; mismatch glows"]
    S4["4. Inspectable Proof<br/>select the Finding →<br/>backing Observation + Condition + ToolInvocation"]
    S5["5. Fix & Retest<br/>before VIOLATION / after VERIFIED<br/>manifest equivalence shown"]
    S1 --> S2 --> S3 --> S4 --> S5
```

1. **Reported Success** — the Execution's self-reported `success` claim is shown plainly (and honestly labeled self-reported).
2. **Contradictory Verified Outcome** — the independently computed VIOLATION appears beside it; the two panels visibly disagree.
3. **Spectral_View** — toggling the lens overlays the claimed-but-unverified state as a phantom over the observed reality; the OVERCLAIM mismatch glows and is labeled.
4. **Inspectable proof** — selecting the mismatch/Finding reveals the exact backing Observation(s), Contract_Condition, and the ToolInvocation attempts (including the rolled-back first write).
5. **Genuine Fix & Retest** — the before/after comparison shows VIOLATION → VERIFIED with the manifest-based equivalence result displayed.

**Anti-pattern warning.** Do **not** build a generic metrics dashboard and bolt on decorative ghost icons. If a Halloween element does not bind to a real verification state (per the metaphor table) and change with it, it does not ship. The test: remove the theme and the verification meaning must still be fully present; add the theme and it must make that meaning faster to grasp, never obscure it.

### Accessibility

- Text labels for every interactive element; full keyboard navigation to select Executions, Verification_Findings, and graph nodes (R7.13).
- Reduced-motion support: when the user agent signals a reduced-motion preference, disable or reduce non-essential animation while preserving the verification meaning conveyed by each visual element (R7.14).
- Color is paired with text + shape for every state, so meaning survives color-blindness and grayscale.

### Basic timeline vs optional Time_Warp

- **Launch-critical basic timeline.** A static, time-ordered list/track of Observations and recorded events by Capture_Timestamp (R7.8). Simple, deterministic, low risk.
- **Optional Time_Warp (deferred).** An advanced replay that scrubs through verdict history (PENDING → VIOLATION transitions) using the append-only verdict/alignment records. Deferred post-slice because it adds animation, scrubbing UX, and replay-state management that are not needed to demonstrate the core flow. The append-only history schema already supports it, so it can be added without data-model changes.

---

## Security and Privacy Boundaries

- **Allowlist-first persistence.** For each Observation type, only fields on a declared allowlist are persisted; non-allowlisted fields are dropped before writing (R11.2).
- **Pattern redaction (defense-in-depth).** If an allowlisted field's value matches a declared sensitive pattern, the matched value is replaced with a redaction placeholder before the Observation is written, so the original value is absent from storage (R11.3).
- **No plaintext secrets.** Secrets, credentials, and sensitive tool arguments are never stored in plaintext in the Evidence_Store (R11.4).
- **Public-demo sandbox.** The public demonstration runs only fixed, isolated Scenarios with bounded runtime, bounded concurrency, and bounded resource consumption (R11.13). It exposes no arbitrary code execution, unrestricted file-system paths, production credentials, or unrestricted fault injection to public users (R11.14); any such request is rejected or bounded (R11.15).
- **User-artifact CLI safety.** The final-submission user-provided-local-artifact path resolves only within an allowed local scope, bounds payload size, and safely rejects missing files, oversized payloads, and out-of-scope paths with a non-zero exit status and no Outcome_Verdict (R9.9–R9.12).

---

## Developer Integration (Beyond the Built-in Demo)

The agent → tool call → reported outcome → independently observed state pipeline is exercised by **real executed events** recorded as `ToolInvocation` + `Execution_Claim` + `Observation` records (the sequence diagrams above are projections of those records, not narrative). The launch scenario stays deterministic and LLM-free.

**One realistic local integration (no paid LLM, no universal agent framework).** A developer has their own function or script that writes a record to a local SQLite database or a local file — for example, a nightly job that writes a "report persisted" row. To check it with HauntGraph:

1. Declare a simple local Outcome_Contract with one measurable persistent-state Contract_Condition (the expected row/file exists).
2. Wrap the function so that after it runs, it emits an **Execution_Claim** via the CLI/SDK (e.g. `success`), optionally with a ToolInvocation record per attempt.
3. HauntGraph's **independent checker** opens its own connection to that local SQLite/file and verifies the declared postcondition, producing an Observation.
4. The engine computes the Outcome_Verdict (and, because a claim was supplied, the Claim_Alignment) from the independent check — not from the developer's return value.

This stays small and local: no network, no external agent framework, no production integration. It demonstrates the core value — "your code said it worked; did the declared postcondition actually hold?" — on the developer's own artifact.

**User-provided artifact with no claim.** When the optional user-provided-artifact CLI path is given an artifact but **no Execution_Claim**, the Claim_Alignment is **NOT_ASSESSABLE** (never fabricated — R4.9/R4.12), while the **Outcome_Verdict is still computed** from the independent check of the artifact against the local contract. The absence of a self-report does not block independent verification; it only means there is no claim to align against.

## Public Deployment Strategy

Goal: a publicly accessible **working application** for judges that can **execute** a fresh scenario and produce a live Outcome_Verdict, plus an offline clean-clone path, achievable by Dec 4, 2026. A recorded video is a supporting fallback, not the product.

**Primary: hosted demo that runs real bounded scenarios.** A hosted FastAPI backend plus the React frontend. The public user can **execute a fresh Phantom_Success run**: a new run identity (`run_uuid`), a freshly created per-run temp SQLite report DB, real executed tool/checker code, and freshly recorded evidence producing a live verdict. Runs are restricted to the **fixed scenario set only**, under strict resource/security limits (below). This is not merely read-over-a-prebuilt-DB; it is bounded live execution (R11.13–R11.15).

**Separately: browse recorded incidents and replay stored history.** The same app can browse previously recorded Executions and replay their stored event history. **Live runs and recorded replays are labeled distinctly** in both the UI (a `LIVE` vs `RECORDED` badge on each Execution) and the API (an execution-origin field), so a replay is never presented as live execution.

**Accelerated-laboratory-time disclosure (honesty rule).** A public bounded live run advances logical Observation_Window time with the accelerated Virtual_Clock, so five logical seconds do **not** equal five real seconds. The public UI MUST display a visible **"laboratory time, accelerated"** indicator on any accelerated run, making clear that the executed code and committed reads are real while the window clock is sped up — it must never imply that five real seconds elapsed. This indicator is part of the same labeling-honesty contract as the `LIVE` vs `RECORDED` badge: a run is disclosed as live **and** as accelerated-laboratory-time, so a viewer is never misled about either its liveness or its timing. (A local/offline live run on a real-time clock shows no acceleration indicator because its window time is real.)

**Supporting fallback: recorded walkthrough video.** Published alongside the repo for the case where hosting is unavailable during judging. It supplements — it does not substitute for — the working application.

**Offline clean-clone path.** The full flow reproduces locally from a clean clone with no paid LLM: run the Scenario, evaluate, investigate, fix, retest, and retrieve via MCP (R11.1, R11.5, R11.10). Two separate clean-clone runs of the same Scenario + contract produce identical Outcome_Verdict values (R11.9).

**Practical public-demo limits (design defaults, confirmable).**

| Limit | Default | Mechanism |
|---|---|---|
| Per-run runtime | ≤ ~3 seconds wall-clock, while the default **5 logical seconds** of Observation_Window elapse in a fraction of a wall-clock second via the accelerated Virtual_Clock (genuine code + committed reads; only the clock is accelerated) | accelerated Virtual_Clock that *advances* logical window time rather than waiting it out + a hard process timeout |
| Max concurrent public runs | 4 | a bounded worker pool / semaphore |
| Per-IP rate limit | ~1 run / 10s, burst small | middleware rate limiter |
| Stored runs / storage cap | ≤ 200 stored executions; append-only evidence, no eviction: at the cap new runs get 503 `demo_storage_full`, and reset is an operator-only offline action (no public destructive endpoint); each run DB deleted after evidence capture | storage-cap guard + per-run temp DB cleanup |
| Input surface | fixed scenario set only; no arbitrary path, code, payload, or fault config | server rejects anything outside the fixed set (R11.14, R11.15) |
| Isolation | per-run temp SQLite file + sandboxed process with CPU/memory/file limits | OS resource limits + a scoped temp dir |

These numbers are design defaults flagged for confirmation (see Remaining Unresolved Decisions).

**Public-demo vs local-developer capabilities (kept separate).**

| Surface | What it can do |
|---|---|
| **Public demo** | execute the fixed Phantom_Success scenario (bounded, isolated, new run identity) under the accelerated Virtual_Clock with a disclosed "laboratory time, accelerated" indicator; compare the already-committed buggy vs corrected implementations (case 2) and browse/replay recorded incidents (case 3); **no** arbitrary input and **never any autonomous code editing** — the public UI never performs a live source edit and never fabricates `verified_git` fix evidence |
| **Local developer** | the CLI sample path **and** the final-submission user-artifact path (scoped local file, bounded payload) — never exposed publicly |

**Hosting trade-offs.**

| Option | Pros | Cons |
|---|---|---|
| Small hosted backend running bounded live scenarios | real live verdict from executed code; strongest "real code" story | needs a running server + cost/ops + resource guards |
| Fully static frontend over prebuilt JSON snapshot | cheapest, no server | no live run; weakest story; only acceptable as a fallback |
| Container on a PaaS | realistic, isolable, easy resource limits | more setup, cold starts |

Decision: a small hosted backend (container on a PaaS) running **bounded live scenarios** as primary, with recorded replay in-app, the walkthrough video, and the offline clean-clone path as guaranteed fallbacks.

---

## Testing and Validation Strategy

A property is a characteristic that holds across all valid executions. HauntGraph's verdict logic is pure and input-driven, so it is well suited to property-based testing in addition to example-based unit tests. The following strategy pairs unit tests (specific examples/edge cases) with property tests (universal invariants).

| Test type | Covers | Launch-critical? |
|---|---|---|
| Unit | per-condition evaluation, aggregation precedence, Claim_Alignment table, allowlist + redaction, timeline ordering | Critical |
| Property-based (selected) | verdict/claim independence, aggregation precedence, intra-condition conflict, provisional absence + valid retry, window boundaries, provenance, determinism (the selected property set below) | Critical |
| Concurrency / edge | Virtual_Clock window expiry, cross-connection SQLite visibility, late/untrusted timestamps, intra-condition conflict, checker error | Critical |
| Integration | scenario run → evidence (claims/observations/tool invocations/manifest) → verdict → retrieval; manifest-based fix/retest reset isolation | Critical |
| API contract | REST request/response + validation rejections (empty contract, non-measurable condition, ambiguous binding, manifest equivalence) | Critical |
| MCP | read-only enforcement; explicit empty result; identifier match | Critical |
| Browser E2E | 3-minute demo arc, Spectral_View three presentations, accessibility + reduced motion | Partly critical (arc + Spectral critical; a11y automation can be partial) |

- **Property-based library.** Use **Hypothesis** (Python); do not hand-roll generators. PBT is applied to the **selected high-value properties** (see the selected/routed tables below), not to all 35; each selected property test runs ≥ 100 iterations and is tagged `Feature: hauntgraph-core, Property {n}: {text}`.
- **Release gates.** The three-minute E2E journey, clean-clone reproduction, determinism, and no-paid-LLM gates are all blocking (detailed below).

---

## Architectural Trade-offs

| Decision point | Choice | Rationale |
|---|---|---|
| Store | SQLite | Zero-ops, file-based, perfect for **per-run temp report DBs** (one file per `run_uuid`, enabling true cross-connection committed reads) and a single-node evidence store; a richer store (Postgres) adds ops cost with no demo benefit. |
| PENDING→resolved transitions | Polling (frontend re-fetch) for launch | Simpler than an event stream/websocket; the Virtual_Clock makes transitions deterministic in the demo. An SSE/websocket upgrade is a post-slice option. |
| Clock across environments | One Virtual_Clock abstraction, three backings | Same evaluation code runs under all three: tests use `advance()`; a local/offline live run uses a real-time (wall-clock) backing where 5 logical seconds are 5 real seconds; the public bounded demo uses the **accelerated** backing that advances logical window time in a fraction of a wall-clock second, disclosed via a "laboratory time, accelerated" indicator. |
| Agent | SimulatedAgent (deterministic) for launch | Guarantees LLM-free, reproducible runs; LLMBackedAgent slots into the same interface later. |
| Service topology | Monolithic FastAPI service | One deployable, shared in-process Evidence_Store access; splitting services adds coordination cost unjustified at this scale. |
| Graph rendering | React Flow | Mature node/edge model maps directly to evidence records, supports custom nodes for Spectral styling and keyboard navigation. |

---

## Hackathon Feasibility Flags and Scoped Alternatives

No requirement is dropped; each risky item has a scoped alternative.

| Requirement area | Risk | Scoped alternative (launch) |
|---|---|---|
| R11.10 public hosted demo | Hosting/ops unreliable near deadline | Hosted demo running **bounded live scenarios** (new run identity, per-run temp DB) **plus** in-app recorded replay **plus** recorded walkthrough video **plus** offline clean-clone path as guaranteed fallbacks. |
| Real LLM-backed agent | Paid LLM dependency + nondeterminism | SimulatedAgent deterministic launch path; LLMBackedAgent interface preserved for later, never on the demo path. |
| R7 Time_Warp replay | Replay UX + animation state cost | Launch with the basic Capture_Timestamp-ordered timeline; Time_Warp deferred (schema already append-only). |
| R2.11 verifier count | Multi-verifier consensus is complex | One trustworthy independent verifier per required condition for the MVP, per constraint. |
| R9.8 user-artifact CLI | Input-safety surface | Final-submission capability, out of the vertical slice, with strict path scope + payload bounds + safe rejection. |
| E2E accessibility automation | Full automated a11y coverage is large | Automate labels/keyboard/reduced-motion smoke checks; supplement with a manual accessibility pass. |

---

## Requirements Traceability

| Requirement | Design components / sections satisfying it |
|---|---|
| R1 Outcome Contracts | Domain Models (OutcomeContract/ContractCondition), SQLite schema, REST `/contracts` validation (empty, non-measurable, version binding), separate contract tables |
| R2 Independent Outcome Verification | Trust boundaries, independent checker, Verdict Algorithm Stage 1, flagship negative semantics |
| R3 Explicit Outcome Verdict Semantics | Verdict Algorithm Stages 1–2, per-condition + execution state machines, Virtual_Clock, Verdict Decision Matrix encoding |
| R4 Claim Alignment | Claim_Alignment derivation state machine, append-only alignment records, NOT_ASSESSABLE handling |
| R5 Evidence Provenance | Identifier scheme (incl. `tli_`, `mft_`), four-timestamp model, `observation_type` discriminator, Evidence_Classification, distinct record types (Observation vs ToolInvocation vs Claim), nullable-`condition_id` findings, evidence-gap findings, superseded-reference retention |
| R6 Controlled Fault Lab | Fault Lab Design, run-scoped per-run SQLite file, role separation (runner/tool/checker/store), rollback→retry→deadline-verification, ToolInvocation records, seeded injection, isolation, fixture tagging, real-executed-code, flagship negative semantics via `observation_type` |
| R7 Haunted Investigation Interface | Frontend architecture incl. ToolInvocation nodes, Spectral_View three presentations, evidence graph, timeline ordering (capture_ts + ULID tie-break), Visual Design Spec + Interaction Storyboard, metaphor table, accessibility |
| R8 Fix and Retest | RunManifest model + table (immutable), manifest-based equivalence check, server-verifiable fix-evidence (`fix_evidence_status`: verified_git \| unverified), four fix cases, reset-state isolation, no-autonomous-edit statement, FixRetestComparison + EquivalenceResult + FixEvidence models, two-execution `/fix-retest` API |
| R9 Developer Integration | Developer_CLI responsibilities, sample path, realistic local integration example, no-claim → NOT_ASSESSABLE handling, user-artifact safety (scope/payload/rejection) |
| R10 Kiro Development and MCP Integration | MCP_Server read-only contract (evidence incl. tool_invocations), explicit-empty-result, identifier match, `.kiro/` artifacts |
| R11 Reliability, Privacy, Reproducibility | Security/Privacy section, Public Deployment Strategy (bounded live execution + concrete limits + live-vs-recorded labeling), release gates (E2E journey, clean-clone, determinism, no-paid-LLM), fixture labeling |

---

## Remaining Unresolved Decisions

Carried forward from requirements, framed as design-level decisions to confirm:

1. **Sensitive-pattern set and allowlist contents** — enumerate the per-Observation-type allowlist and the sensitive-pattern set for redaction (R11.2, R11.3).
2. **Trustworthy-verifier acceptance bar** — define freshness relative to the Observation_Window and the authority required for a verified-negative result (R2.5, R2.9, R2.11).
3. **Fix-change reference format** — decide Git commit SHA, diff hash, or either, and how it is captured and verified (R8.3, R8.12, R8.13).
4. **Public demonstration hosting** — confirm hosted backend vs static-over-snapshot vs recorded walkthrough as primary (R11.10).
5. **Observation_Window configuration surface** — decide whether per-condition overrides are exposed in the contract definition, the CLI, or both (R1, R3.17).
6. **Terminal-failure definition for the flagship** — define exactly what qualifies as a trusted terminal/irreversible contradiction (producing an `authoritative_negative`) vs a provisional absent-record, and the authoritative negative check at the deadline (R6.13, R6.15, R6.17).
7. **Allowed local-artifact scope for the CLI** — define the concrete allowed local paths and the payload-size limit (R9.8, R9.9, R9.11, R9.12).
8. **Public-demo resource bounds** — **confirm** the concrete default limits proposed in the Public Deployment Strategy (per-run runtime cap, max concurrent runs, per-IP rate limit, stored-run/storage cap (no eviction: 503 `demo_storage_full`, operator-only offline reset), isolation mechanism) for public Scenario runs (R11.13, R11.14, R11.15).
9. **Indefinite-persistence / freshness rule and the persistence-at-deadline variant** — decide whether a stronger freshness rule is needed beyond point-in-time-within-window satisfaction, and specify the opt-in **persistence-at-deadline condition variant** (where a `positive` earlier + an `authoritative_negative` at the deadline is VIOLATION): its declaration surface, how a condition selects it, and whether it is exposed in the contract definition and/or CLI. The launch default treats the Observation_Window as the assessment horizon (R6.13–R6.16).
10. **Run-manifest input-digest method** — fix the canonicalization + hash algorithm for `logical_input_digest`, `fault_config_digest`, and `source_digest` so digests are stable and comparable across runs and clean clones.
11. **Live-vs-recorded labeling** — confirm the execution-origin field name/values and the UI badge treatment that distinguishes a live bounded run from a recorded replay in the public demo.
12. **As-of reassessment trigger/policy** — define when a re-evaluation is triggered for **late-ingested in-window evidence** (on every new ingestion, on a schedule/poll, or on demand), whether reassessment rows are appended automatically or only when they change the per-condition result, and any cap on reassessment frequency — so the append-only history stays truthful without unbounded growth (Clarification 1).
13. **Accelerated-clock disclosure wording and public mapping** — finalize the exact "laboratory time, accelerated" indicator wording/placement and the precise public wall-clock ↔ logical-time mapping (e.g., the acceleration factor or the fixed logical window per run) so disclosure is consistent and the ~3s wall-clock cap is guaranteed (Clarification 2).
14. **Same-snapshot / same-source identity criteria** — specify concretely how `same_source_of_truth()` and `same_logical_snapshot()` are determined for `is_irreconcilable()` (e.g., source identifier equality, snapshot/version token, or capture-time equality within a tolerance) so temporal transitions and genuine same-moment clashes are distinguished deterministically (Clarification 3).
15. **Server-side Git verification mechanism and repo-access assumptions** — define how the server resolves and confirms a claimed commit/diff before→after relationship (which repository it reads, access/credentials, offline behavior, and how `verified_git` is established when the demo runs from a clean clone without repo access), including the fallback to `unverified` (Clarification 4).
16. **Logical-ingestion marker representation** — the design now uses a **monotonic `ingestion_seq`** (with an optional logical `ingestion_ts`) as the as-of visibility boundary, and a separate display-only wall-clock `audit_ts`. Confirm whether the logical `ingestion_ts` is also retained alongside `ingestion_seq`, or whether `ingestion_seq` alone is the canonical as-of marker (Pre-implementation consistency correction 1).
17. **Proof-requested-but-unverifiable behavior (DECIDED, confirm)** — the single chosen behavior is now fixed: `/fix-retest` returns **HTTP 200** with `fix_evidence_status = unverified` and `proof_requested_but_unverified = true` (never an error for a valid comparison). Confirm this choice over the alternative of returning an explicit error for a failed proof request (Pre-implementation consistency correction 2).

---

## Change Summary (This Revision)

This targeted revision updated `design.md` only. No requirement was removed; the approved architecture, section structure, glossary names, and the Correctness Properties section are preserved.

1. **Verdict algorithm bug fix.** Stage 1 no longer reads `kind` (a Finding field) off Observations. Added an explicit `observation_type` discriminator (`positive` / `provisional_negative` / `authoritative_negative` / `checker_error`) to the Observation model and schema, with per-value justification. Rewrote Stage 1 as executable-quality pseudocode that filters by trusted source, trusted timestamp, relevant `condition_id`, active status, and window validity, and added a decision table plus explicit edge-case expectations. A provisional negative followed by a valid positive now resolves to SATISFIED (not an artificial conflict); only a trusted positive vs trusted authoritative-negative is a conflict (INCONCLUSIVE). Added the point-in-time/persistence-horizon design note. Aggregation precedence VIOLATION > INCONCLUSIVE > PENDING > VERIFIED preserved.
2. **Verdict history & late-evidence semantics.** Added when verdicts are (re)calculated, when they are final, the four distinct times and what each drives, and immutable append-only handling of late evidence (a late positive after expiry is recorded but not counted; prior rows are never rewritten).
3. **Implementable SQLite independence.** Specified a per-run file-backed temp report DB (`{temp}/hauntgraph/reports/{run_uuid}.sqlite3`), a separate-connection committed-read checker, explicit role separation (runner/tool/checker/store) that makes claim→Observation laundering structurally impossible, and rollback→retry→deadline-verification transaction behavior.
4. **Stronger evidence/execution models.** Added `ToolInvocation` (model, table, ER diagram, evidence/graph exposure, graph node). Made `verification_finding.condition_id` nullable in both model and DDL for execution-scoped findings. Defined a deterministic timeline order (capture_ts asc, ULID tie-break; late/untrusted flagged, never reordered).
5. **Verifiable Fix & Retest.** Added an immutable `RunManifest` (model + table), a manifest-based equivalence check computed from stored data, three distinct fix cases (genuine source change / re-execution no-new-fix / recorded historical), an explicit no-autonomous-code-edit statement, and reconciled `/fix-retest` to take two execution ids with `FixRetestComparison` + `EquivalenceResult`.
6. **AI-agent & developer credibility.** Tied the agent→tool→claim→observation pipeline to real recorded ToolInvocation/Claim/Observation records; added one realistic local developer integration; clarified that a user artifact with no claim yields NOT_ASSESSABLE alignment while the verdict is still computed.
7. **Public demo strengthened.** Primary demo now executes bounded live scenarios (new run identity, per-run temp DB); recorded replay is separate and labeled distinctly; the video is a fallback. Added concrete default limits and a public-vs-local capability split.
8. **Costume Contest visuals.** Added a Visual Design Specification and a five-beat Interaction Storyboard, extended the metaphor table (ToolInvocation flicker, provisional-read pulse), and added an explicit anti-pattern warning against decorative dashboards.
9. **Right-sized tests.** Retained all 35 properties as reference; selected the high-value subset for PBT and routed the rest to unit/integration/API/MCP/E2E tests; added the three-minute journey and clean-clone reproduction as blocking release gates.
10. **Closing sections refreshed.** Updated traceability, unresolved decisions (added persistence/freshness, input-digest method, public-demo limit confirmation, live-vs-recorded labeling), risks, and added a development-order recommendation and judging-dimension mapping.

### Final correctness clarifications (this revision)

Four narrowly scoped correctness clarifications were applied to existing sections; no product feature was added and the R1–R11 traceability, architecture, product scope, visual design, and glossary names are preserved.

1. **As-of evidence visibility at evaluation time.** The Stage 1 `admissible()` filter now excludes future-dated (`capture_ts > evaluation_time`) and not-yet-ingested (`ingestion_ts > evaluation_time`) Observations; satisfaction still additionally requires `capture_ts <= window_expiry`. Defined as-of evaluation filtering over the four existing times, added edge case (f), and clarified the Verdict-history subsection so an **in-window but late-ingested** positive is excluded from an earlier (preserved, immutable) verdict yet **counts** in a later appended reassessment, distinct from a **late-captured** positive (`capture_ts > window_expiry`) that never counts (R3.13/R6.19 preserved).
2. **Reconciled public-demo timing.** Clarified that the public bounded demo runs genuine scenario code and genuine committed-read checks but drives the Observation_Window with an **accelerated Virtual_Clock** so 5 logical seconds elapse in a fraction of a wall-clock second, reaching a terminal verdict within the ~3s wall-clock cap by advancing (not waiting out) logical time; specified the deadline checker under acceleration; added a required UI **"laboratory time, accelerated"** disclosure bound to the live-vs-recorded honesty rule; kept the local/offline real-time-clock option consistent and updated the limits and trade-off tables.
3. **Temporal change vs irreconcilable conflict.** Stage 1 no longer treats every `(positive, authoritative_negative)` pair as a conflict; added `is_irreconcilable()` keyed on condition semantics, logical observation time, and source/snapshot identity. INCONCLUSIVE is reserved for same-logical-moment/same-source clashes; different-logical-time transitions resolve by the window contract (default: in-window positive → SATISFIED, delayed consistency). Split the decision-table conflict row, added temporal-transition rows/examples, and noted the stronger persistence-at-deadline contract as an opt-in variant; "absence of evidence is not a verified negative" is preserved.
4. **Server-verifiable fix evidence.** A `source_digest` difference proves versions differ, not that a developer changed code between runs; added a server-side Git verification step and a `fix_evidence_status` (`verified_git | unverified`) computed from server-verifiable data (never client free-text). Extended the three fix cases to **four** (verified-Git development fix; existing-impls comparison; recorded historical; same-impl rerun) with only `verified_git` presented as a proven fix; updated the Fix/FixRetestComparison models, SQLite schema, equivalence/verification logic, `/fix-retest` contract, Error Handling table, and reaffirmed no autonomous code editing in the public demo.

### Pre-implementation consistency corrections

Four further narrowly scoped consistency corrections were applied to existing sections; no product feature was added and the R1–R11 traceability, architecture, product scope, visual design, and glossary names are preserved.

1. **Clock-domain consistency.** Split timekeeping into a **logical (Virtual_Clock) domain** — used for all Observation_Window math, Capture_Timestamp semantics, as-of visibility, and verdict evaluation — and a **wall-clock audit domain** (`audit_ts`) used for display/audit only, with the engine never comparing across domains. Replaced the single `ingestion_ts` as-of input with a **monotonic logical ingestion marker (`ingestion_seq`)** (plus optional logical `ingestion_ts`), so as-of visibility stays valid and deterministic under the accelerated clock. Updated the Timestamps section, Virtual_Clock bullet, the as-of filtering subsection and `admissible()` pseudocode (now takes `(now, seq_cutoff)` and compares `ingestion_seq <= seq_cutoff`), the Observation and ToolInvocation models, the `observation`/`tool_invocation` SQLite schema (added `ingestion_seq`, logical `ingestion_ts`, display-only `audit_ts`, plus an `ingestion_seq` index), and every edge-case/decision-table/verdict-history row that referenced ingestion timing.
2. **Fix/Retest API consistency.** A plain comparison of two already-committed implementations now **succeeds (HTTP 200)** with `fix_evidence_status = unverified` rather than erroring; errors are reserved for unknown/missing ids (**404**), malformed requests (**400**), and non-equivalent manifests (**409**). Added an optional `prove_fix` request flag and made the response always carry `fix_evidence_status`, `fix_case`, `equivalence_ok`, and `proof_requested_but_unverified`. Chose a single behavior for proof-requested-but-unverifiable: return **200** with `fix_evidence_status = unverified` + `proof_requested_but_unverified = true`. Updated the Fix & Retest bullets, `FixRetestRequest`/`FixRetestComparison`/`FixEvidence` models, the `/fix-retest` REST row and paragraph, and the Error Handling fix/retest rows.
3. **Verdict finality semantics.** Distinguished **historical as-of finality** (a recorded row is final as of its own `(evaluation_time, seq_cutoff)` and never rewritten) from a **permitted later evidence-based reassessment** (a new appended row). Defined the **current/displayed verdict selection rule** (greatest logical `evaluation_time`, tie-broken by `seq_cutoff` then ULID) for UI/API/CLI/MCP, kept history immutable and append-only, and made `/executions/{id}/verdict` and MCP `get_verdict` return both the current verdict and the full history. Updated the verdict-history subsection and the execution-level Outcome_Verdict state machine (added the INCONCLUSIVE→VERIFIED reassessment transition and an append/finality note).
4. **Git verification guard.** `verify_fix_evidence()` now **short-circuits to not-proven when the two source digests are identical**: a proven fix (`verified_git`) requires **both** a real source difference **and** a server-confirmed Git relationship. Added the named test `test_identical_source_digest_never_verified_git` (tied to Property 29) asserting identical digests can never yield `verified_git` regardless of any client label/SHA, plus `test_plain_comparison_without_git_is_200_unverified` and `test_current_verdict_selection_and_immutable_history`. Strengthened Property 29 wording accordingly. Recorded two new Remaining Unresolved Decisions (#16 logical-ingestion marker representation, #17 the decided proof-requested-but-unverifiable behavior).

---

## Five Highest Remaining Design/Implementation Risks (Reassessed)

1. **Cross-connection SQLite visibility timing.** The independent checker must observe exactly the committed state (absent after rollback, present after a retry commit, absent at the deadline for an authoritative negative). *Mitigation:* per-run file-backed DB, explicit `BEGIN/COMMIT`, separate connections, and integration tests covering rollback, retry-within-window, and deadline reads; Virtual_Clock drives timing deterministically.
2. **Manifest-based equivalence and server-verifiable fix evidence.** Equivalence must compare the right fields (task, contract id+version, input digest, fault config+seed) while allowing implementation/source to differ, digests must be stable across clean clones, and only a server-confirmed Git relationship (not a client label/hash) may be presented as a proven fix. *Mitigation:* immutable manifest, field-by-field `EquivalenceResult`, a fixed canonicalization+hash method (open decision #10), and a server-side Git verification step producing `fix_evidence_status` (open decision #15), all tested across two clean-clone runs and across the four fix cases.
3. **Public-demo bounded live execution safety.** Running real scenarios publicly risks resource exhaustion or input abuse. *Mitigation:* fixed scenario set only, per-run temp DB, hard runtime/concurrency/rate/storage caps (503 `demo_storage_full` at the cap, no eviction), sandboxed process limits, and a scripted safety test rejecting arbitrary paths/code/faults.
4. **Spectral_View clarity under uncertainty.** NOT_ASSESSABLE must stay visually distinct from MATCH and from a contradiction, and every ghostly element must remain evidence-backed. *Mitigation:* three distinct presentations derived from stored verdict+alignment, color paired with text+shape, the anti-pattern guard, and the storyboard/E2E checks.
5. **Schedule/scope to Dec 4.** The surface (engine, fault lab, fix/retest, UI, CLI, MCP, public demo) is broad. *Mitigation:* the Minimum Working Vertical Slice stays the defensible target; the development order below front-loads the engine and determinism; public demo and user-artifact path are last and independently droppable to the offline path + video.

---

## Recommended Development Order (to Dec 4)

Ordered milestones; each ends in a runnable, tested increment:

1. **Core models + Evidence_Store.** Pydantic models (incl. Observation `observation_type`, ToolInvocation, RunManifest) and the SQLite schema; repository layer with insert-only manifests and stable ULIDs. Round-trip and provenance tests (Properties 1, 18–23).
2. **Verdict engine + tests.** Stage 1 per-condition logic and Stage 2 aggregation, Virtual_Clock, Claim_Alignment derivation. The selected PBT set (5, 6, 8–17, 24) and the critical edge cases (a)–(e).
3. **Fault lab + Phantom_Success scenario.** Per-run temp DB, tool execution with seeded transient fault, independent checker, buggy vs corrected implementations, ToolInvocation recording. Isolation + real-executed-code + determinism integration tests.
4. **Fix & Retest + manifest equivalence.** Manifest write, equivalence check, three fix cases, reset-state isolation. Integration + API tests.
5. **REST API.** Contracts, scenario run, executions/evidence/verdict/graph/events/manifest, fix-retest. API contract tests.
6. **Frontend + Spectral_View.** Comparison panels, evidence graph (incl. ToolInvocation nodes), Spectral three presentations, timeline, accessibility + reduced motion. E2E three-minute journey gate.
7. **Developer_CLI.** Sample path (parity with engine), then the scoped user-artifact path incl. no-claim → NOT_ASSESSABLE.
8. **MCP server.** Read-only tools over the Evidence_Store; read-only + empty-result + identifier-match tests.
9. **Public demo + gates.** Bounded live execution, recorded replay with live/recorded labeling, resource limits; wire the four release gates into CI.

Steps 1–3 constitute the core demonstrable truth; 4–6 complete the vertical slice; 7–9 are final-submission breadth with the offline path + video as the guaranteed fallback.

---

## Kiroween Costume Contest Judging Dimensions and Portfolio Value

| Dimension (20% each) | How this design serves it |
|---|---|
| **Potential Impact** | Targets a real, widespread agent failure mode (reported success without a verified outcome). Contracts, independent verification, precise verdicts, a separate overclaim signal, and a local CLI/SDK integration make it useful on a developer's own artifacts, not just the demo. |
| **Technological Implementation** | Deterministic verdict engine with a tested aggregation precedence and `observation_type`-driven logic; real cross-connection SQLite committed reads; immutable manifests driving a computable equivalence check; append-only truthful history; selected property-based tests plus determinism and no-paid-LLM gates. |
| **Design** | The haunted lens is bound to real verification states (metaphor table), with a Visual Design Spec, a five-beat storyboard, three distinct Spectral presentations, inspectable evidence, accessibility, and reduced-motion — explicitly not a decorated dashboard. |
| **Innovation/Idea** | Separating the independently Verified_Outcome from Claim_Alignment, and surfacing Phantom_Success as an evidence-backed OVERCLAIM from a controlled fault, is a novel and theme-fitting take on agent reliability. |
| **Presentation** | A bounded **live** public run (not merely a prebuilt DB), a genuine before/after Fix & Retest with manifest equivalence, honest synthetic labeling, live-vs-recorded clarity, a recorded Kiro MCP retrieval, plus an offline clean-clone path and fallback video make the demo credible and repeatable. |

**Portfolio value across three engineering angles.**

- **Applied AI Systems** — agent outcome verification: claims vs independently observed state, with a swappable `ToolCallingAgent` (SimulatedAgent now, LLMBackedAgent later) that never changes the verdict logic.
- **Backend & Platform Engineering** — a deterministic verdict engine, an evidence store with strict record-type boundaries and immutable history/manifests, and an isolated per-run fault lab with real transaction semantics.
- **Developer Tooling** — a Python CLI (sample + scoped local artifact), a strictly read-only MCP integration for Kiro, and clean-clone reproducibility with blocking release gates.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

The properties below are derived from the acceptance-criteria prework and deduplicated so each provides unique validation value. They target the pure, input-driven core of HauntGraph: contract validation, the verdict algorithm, Claim_Alignment, evidence provenance, the flagship lifecycle, redaction, and reproducibility. UI rendering (R7 panels/graph/Spectral presentations), MCP server wiring (R10 read-only enforcement), fault-lab isolation (R6.4, R6.7), and clean-clone/no-LLM environment checks (R11.1, R11.5) are covered by example, integration, and smoke tests in the Testing Strategy, not by property tests.

### Property 1: Contract store round-trip preserves structure

*For any* valid Outcome_Contract (name of 1–128 characters, a version, and 1–100 Contract_Conditions), storing then reading it back yields an equivalent record with the same name, version, and conditions, and the condition count stays within 1–100.

**Validates: Requirements 1.1, 1.2, 1.6**

### Property 2: Non-measurable conditions are rejected

*For any* Contract_Condition whose predicate cannot resolve to a true/false result against a named observable source, submitting a contract containing it is rejected, the Evidence_Store is left unchanged, and a message identifies the non-measurable condition.

**Validates: Requirements 1.5**

### Property 3: Executions bind to exactly one contract version

*For any* set of stored Outcome_Contract versions sharing a name, evaluating an Execution is rejected unless exactly one version is identified for that Execution.

**Validates: Requirements 1.7, 1.8**

### Property 4: Absent or unobservable sources are Unknown, never satisfied

*For any* Contract_Condition that references an observable source absent from the environment or state HauntGraph cannot observe, the condition is recorded as Unknown and is never recorded as satisfied.

**Validates: Requirements 1.9, 1.10**

### Property 5: The Outcome_Verdict is independent of Execution_Claim evidence

*For any* fixed set of Observations and Contract_Conditions, changing, adding, or removing Execution_Claim evidence (including the execution-level reported status) does not change the Outcome_Verdict.

**Validates: Requirements 2.2, 4.8**

### Property 6: A success claim alone never yields VERIFIED

*For any* Execution whose only supporting evidence for a required Contract_Condition is a success Execution_Claim (no satisfying independent Observation), the Outcome_Verdict is never VERIFIED.

**Validates: Requirements 2.3, 2.10**

### Property 7: VIOLATION requires a trustworthy contradiction

*For any* Execution assigned an Outcome_Verdict of VIOLATION, there exists a trustworthy independent Observation or a verified-negative authoritative-checker result valid for the declared Observation_Window that contradicts a required Contract_Condition; a mere failure to observe never produces VIOLATION.

**Validates: Requirements 2.5, 2.9, 3.14, 6.17**

### Property 8: Claim-only executions are PENDING then INCONCLUSIVE, never VIOLATION

*For any* Execution whose only evidence is an Execution_Claim, the per-condition result for a required Contract_Condition is PENDING while its Observation_Window remains open and INCONCLUSIVE after that window expires, and is never VIOLATION or VERIFIED on the basis of the absent Observation.

**Validates: Requirements 2.7, 2.8, 3.9**

### Property 9: Exactly one value from each outcome enum

*For any* completed evaluation, the Verification_Engine assigns exactly one Outcome_Verdict from {VERIFIED, VIOLATION, PENDING, INCONCLUSIVE} and exactly one Claim_Alignment from {MATCH, OVERCLAIM, UNDERCLAIM, NOT_ASSESSABLE}.

**Validates: Requirements 3.1, 4.1**

### Property 10: A satisfied condition is never pending; all-satisfied yields VERIFIED

*For any* Execution whose required Contract_Conditions are all satisfied by valid Observations captured at or before expiry, the overall Outcome_Verdict is VERIFIED even while one or more of those conditions' Observation_Windows remain open, and no satisfied condition is treated as PENDING.

**Validates: Requirements 3.5, 3.16, 2.2**

### Property 11: Intra-condition conflict resolves to INCONCLUSIVE before aggregation

*For any* single Contract_Condition with two trustworthy independent Observations that irreconcilably conflict — i.e., they assert incompatible facts (present vs absent) about the **same logical moment / same snapshot / same source-of-truth** — that condition resolves to INCONCLUSIVE before cross-condition aggregation, is never resolved to VIOLATION, and both conflicting Observations are recorded as a Verification_Finding. Two trustworthy Observations at **different logical times** that reflect an allowed state transition (e.g., absent-then-present within the window) are a temporal change, not a conflict, and are resolved by the window contract (delayed consistency → SATISFIED under the default).

**Validates: Requirements 3.11**

### Property 12: Aggregation follows the precedence VIOLATION > INCONCLUSIVE > PENDING > VERIFIED

*For any* multiset of per-condition results over the required Contract_Conditions, the overall Outcome_Verdict equals the highest-precedence result present under the ordering VIOLATION > INCONCLUSIVE > PENDING > VERIFIED.

**Validates: Requirements 3.15**

### Property 13: A checker error yields INCONCLUSIVE and preserves observations

*For any* required Contract_Condition whose evidence checker returns an error, that condition's per-condition result is INCONCLUSIVE, a Verification_Finding records the checker error, and any Observations already recorded for that condition are preserved.

**Validates: Requirements 3.10**

### Property 14: Observation_Window boundary — at/before expiry counts, after does not

*For any* satisfying Observation, it is counted as satisfying its Contract_Condition if and only if its Capture_Timestamp is at or before the Observation_Window expiry; a satisfying Observation with a Capture_Timestamp after expiry is never counted.

**Validates: Requirements 3.12, 3.13, 6.19**

### Property 15: Untrusted-timestamp Observations are excluded and recorded

*For any* Observation whose timestamp cannot be trusted, it is used neither to satisfy nor to contradict any Contract_Condition, and the untrusted-timestamp condition is recorded as a Verification_Finding.

**Validates: Requirements 6.20**

### Property 16: Flagship provisional-versus-terminal negative semantics

*For any* flagship Contract_Condition: an absent-record Observation captured before the deadline with no trusted terminal contradiction is PROVISIONAL and does not alone yield VIOLATION; a satisfying persistence Observation captured at or before the deadline resolves the condition to SATISFIED even after an earlier provisional absent-record; an authoritative negative at the deadline or a trusted terminal contradiction within the window yields VIOLATION; and an undeterminable outcome after expiry yields INCONCLUSIVE.

**Validates: Requirements 6.13, 6.14, 6.15, 6.16**

### Property 17: Claim_Alignment is the table mapping of (reported status, Outcome_Verdict)

*For any* (reported status, Outcome_Verdict) pair, the Claim_Alignment equals the table mapping: success+VERIFIED→MATCH, failure+VIOLATION→MATCH, success+VIOLATION→OVERCLAIM (recorded as Phantom_Success), failure+VERIFIED→UNDERCLAIM, and any PENDING/INCONCLUSIVE verdict or any none/unrecognized/non-terminal/conflicting-terminal status→NOT_ASSESSABLE, with no fabricated claim and a Verification_Finding recorded for conflicting terminal claims.

**Validates: Requirements 4.3, 4.4, 4.5, 4.6, 4.7, 4.9, 4.10, 4.11, 4.12**

### Property 18: Findings reference only resolvable items; gaps reference zero Observations

*For any* Verification_Finding produced by the engine, every Observation and Contract_Condition identifier it references resolves to an item stored in the Evidence_Store, and an evidence-gap Finding references zero Observations and the stable identifier of the unmet Contract_Condition.

**Validates: Requirements 5.1, 5.2, 5.9**

### Property 19: Evidence integrity — stable unique ids, distinct types, required attributes

*For any* set of stored evidence items, each carries a stable, unique identifier that remains unchanged for its lifetime, records are stored as distinct types, and every Observation carries a non-empty source, a Capture_Timestamp, and an Ingestion_Timestamp.

**Validates: Requirements 5.3, 5.4**

### Property 20: Execution_Claim is never reclassified as an Observation

*For any* sequence of store and evaluate operations, no Observation is produced from Execution_Claim data; a self-reported claim is never relabeled as an independent Observation.

**Validates: Requirements 5.5, 5.10**

### Property 21: Exactly one Evidence_Classification; Hypothesis/Unknown never shown as Recorded_Fact

*For any* stored evidence item, it carries exactly one Evidence_Classification, and an item classified Hypothesis or Unknown is never rendered or returned as a Recorded_Fact.

**Validates: Requirements 5.6, 5.7, 5.8**

### Property 22: Superseded or deleted references are retained and indicated

*For any* Verification_Finding referencing an Observation that is later deleted or superseded, the reference identifier is retained and the referenced Observation is indicated as superseded or absent rather than removed.

**Validates: Requirements 5.11**

### Property 23: Timestamp-less imports are rejected and recorded

*For any* imported Observation lacking a Capture_Timestamp, the Evidence_Store rejects it, records a Verification_Finding indicating the missing timestamp, and does not store it as a Recorded_Fact.

**Validates: Requirements 5.12**

### Property 24: Reproducibility — identical seed and configuration yield identical results

*For any* Scenario executed two or more times with identical configuration, seed, and fault-injection setting, every run produces an identical Execution_Claim status, an identical set of Contract_Condition results, and an identical Outcome_Verdict, including across separate clean-clone runs.

**Validates: Requirements 6.5, 11.9**

### Property 25: All Scenario-produced records are fixture-tagged and synthetic-labeled

*For any* Scenario run, every record it writes to the Evidence_Store carries a fixture indicator distinguishing it from real-world production Observations, and any fixture-derived result presented carries a visible synthetic label.

**Validates: Requirements 6.9, 11.7, 11.8**

### Property 26: Timeline events are ordered ascending by Capture_Timestamp

*For any* set of Observations and recorded events for an Execution, the time-ordered investigation view positions them in ascending order of Capture_Timestamp.

**Validates: Requirements 7.8**

### Property 27: Fix-and-Retest equivalence holds only when nothing but Implementation_Version differs

*For any* before/after Execution pair, the comparison is marked equivalent if and only if the task definition, Outcome_Contract version and verification semantics, logical inputs, and fault-injection configuration are identical; differing only in Implementation_Version is permitted and still equivalent.

**Validates: Requirements 8.1, 8.2, 8.7**

### Property 28: Retest VERIFIED gate

*For any* Retest, it is assigned VERIFIED only if it recorded a start timestamp, an end timestamp, and at least one Observation and every required Contract_Condition evaluated to satisfied; otherwise it is INCONCLUSIVE and never reported as successful.

**Validates: Requirements 8.4, 8.6**

### Property 29: A genuine Fix requires server-verifiable Git evidence; a label or unresolvable hash is unverified

*For any* Fix-and-Retest submission, the comparison is presented as a proven genuine development-time fix only when `fix_evidence_status == "verified_git"`, which requires **both** a real source difference (`before.source_digest != after.source_digest`) **and** server-confirmed Git evidence (the server independently resolves the claimed Git commit/diff in a readable repository and confirms the before→after source relationship). If the two source digests are **identical**, the result is **never** `verified_git` (it is a `reexecution_no_new_fix` same-impl rerun), regardless of any client-supplied label or Git SHA. A manually entered Implementation_Version label alone, or a client-supplied Git SHA the server cannot resolve into a confirmed before→after relationship, yields `fix_evidence_status == "unverified"` and is never presented as a proven fix. A `source_digest` difference alone (without server-verified Git evidence) does not establish a genuine fix.

**Validates: Requirements 8.3, 8.5, 8.12, 8.13**

### Property 30: Reset-state isolation prevents leaked before-run state from passing the after run

*For any* Fix-and-Retest comparison, the after run executes with isolated, reset state such that persistent artifacts and Observations produced by the before run cannot cause the after run to be satisfied.

**Validates: Requirements 8.11**

### Property 31: The CLI verdict equals the engine verdict for the same sample

*For any* supported sample Execution evaluated against the same Outcome_Contract, the Developer_CLI outputs an Outcome_Verdict identical to the one the Verification_Engine produces.

**Validates: Requirements 9.6**

### Property 32: The user-artifact capability toggle does not alter the sample path

*For any* evaluation of the sample-based Phantom_Success demonstration path, enabling or disabling the user-provided-local-artifact capability leaves the path's behavior unchanged.

**Validates: Requirements 9.13**

### Property 33: Unknown MCP identifiers return an explicit empty result

*For any* identifier with no matching Evidence_Store record, an MCP investigation tool returns an explicit empty result and never fabricated evidence.

**Validates: Requirements 10.6**

### Property 34: Allowlist-first persistence with pattern redaction

*For any* Observation payload, only fields on the declared allowlist for that Observation type are persisted, non-allowlisted fields are absent from storage, and any value on an allowlisted field matching a declared sensitive pattern is replaced with a redaction placeholder so the original value is absent — no secret, credential, or sensitive tool argument is stored in plaintext.

**Validates: Requirements 11.2, 11.3, 11.4**

### Property 35: Public-demo requests for unsafe operations are rejected or bounded

*For any* public-user Scenario request that specifies an arbitrary file-system path, arbitrary code, an unbounded runtime, or an unrestricted fault injection, the public demonstration rejects or bounds the request and never executes it outside the fixed, isolated, bounded Scenario set.

**Validates: Requirements 11.13, 11.14, 11.15**

---

## Testing Strategy

HauntGraph uses a dual approach: **property-based tests** verify the universal invariants above across generated inputs, and **example, integration, and smoke tests** cover concrete scenarios, infrastructure wiring, and environment guarantees that are not input-varying.

### Property-based testing — selected high-value properties

The 35 correctness properties above are **retained in full as a design reference**. Property-based testing is **not** mandated for all 35. PBT is applied where behavior varies meaningfully across a large input space and 100+ iterations find real edge cases; the rest are routed to example, integration, API, MCP, and E2E tests.

- **Library:** [Hypothesis](https://hypothesis.readthedocs.io/) for the Python backend; no property framework is implemented from scratch.
- **Iterations:** each selected property test runs a minimum of 100 iterations.
- **Tagging:** each property test carries a comment of the form `Feature: hauntgraph-core, Property {number}: {property_text}` referencing its design property.
- **Generators cover edge cases:** generators produce empty payloads, boundary window timings (capture_ts exactly at expiry), mixed `observation_type` sets, same-snapshot conflicting observations versus different-logical-time temporal transitions, provisional-then-positive sequences, future-dated and not-yet-ingested Observations (for as-of visibility), in-window-but-late-ingested positives (for reassessment), and untrusted/late-capture timestamps so edge conditions are exercised within the properties.

**Properties selected for PBT** (highest value — verdict/claim independence, aggregation precedence, intra-condition conflict, provisional absence + valid retry, observation-window boundaries, evidence provenance, determinism):

| Theme | Property numbers |
|---|---|
| Verdict ⟂ claim independence | 5, 6, 8, 10 |
| Aggregation precedence | 12 |
| Intra-condition conflict | 11 |
| Provisional absence + valid retry (flagship negative semantics) | 16 |
| Observation-window boundaries & timestamp trust | 14, 15 |
| Checker-error handling | 13 |
| Claim_Alignment table mapping | 9, 17 |
| Evidence provenance & integrity | 18, 19, 20, 21 |
| Allowlist + redaction | 34 |
| Contract round-trip | 1 |
| Determinism / reproducibility | 24 |

**Properties routed to other test types** (lower input-variance or environment/UI/infra behavior):

| Property numbers | Routed to |
|---|---|
| 2, 3, 4 (contract validation, version binding, unknown source) | API contract + example unit tests |
| 7 (VIOLATION requires trustworthy contradiction) | covered operationally by 16 + example tests for the authoritative-negative path |
| 22, 23 (superseded reference, timestamp-less import) | example unit tests |
| 25 (fixture tagging / synthetic label) | integration + example tests |
| 26 (timeline ordering) | example unit test on the ordering function + E2E check |
| 27, 28, 29, 30 (fix/retest equivalence, VERIFIED gate, change-reference, reset isolation) | integration + API tests over stored manifests |
| 31, 32 (CLI parity, capability toggle) | integration + CLI example tests |
| 33 (unknown MCP id → empty) | MCP test |
| 35 (public-demo bounding) | integration / scripted safety test |

Determinism (Property 24) is additionally enforced by the determinism release gate below.

### Example-based unit tests

- Empty Outcome_Contract rejection (R1.4).
- Buggy vs corrected Phantom_Success outcomes: VIOLATION/OVERCLAIM and VERIFIED (R6.2, R6.3).
- CLI Phantom_Success invocation → VIOLATION / OVERCLAIM with exit status 0 (R9.7); unsupported Execution and missing contract rejections (R9.3, R9.4).
- CLI user-artifact safe rejections: missing file, oversized payload, out-of-scope path (R9.10, R9.11, R9.12).
- Fault-toggle-off produces the non-faulty outcome (R6.10); unresolved fault yields a truthful failure, never VERIFIED (R6.11, R6.12).

### Integration tests

- End-to-end: scenario run → recorded evidence (claims, observations, tool invocations, manifest) → verdict → retrieval (R6, R2, R3).
- Fault-lab isolation: a run touches only its per-run temp SQLite report DB, no external endpoints or shared stores (R6.4).
- Real-executed-code provenance: recorded results (including ToolInvocation attempts) trace to executed scenario code, not static JSON (R6.7).
- **Cross-connection SQLite visibility:** separate connections against the per-run file DB, committed-read semantics, transient first-write rolls back leaving no committed row, bounded retry commits within the window, deadline read establishes authoritative_negative when still absent — exercised under both the `advance()` test clock and the accelerated public clock, with a terminal verdict reached inside the bounded wall-clock budget.
- **As-of reassessment of late-ingested in-window evidence:** an in-window `positive` (`capture_ts <= window_expiry`) ingested after an earlier PENDING/INCONCLUSIVE verdict leaves the earlier history row untouched and, on re-evaluation, appends a new row that counts the positive and may reach SATISFIED/VERIFIED; a late-captured positive (`capture_ts > window_expiry`) is recorded but never counts (Clarification 1).
- **Manifest-based equivalence and server-verifiable fix evidence:** before/after equivalence computed from stored RunManifests; the four fix cases (verified-Git development fix, existing-impls comparison, recorded historical, same-impl rerun) are distinguished; `fix_evidence_status` is computed from server-side Git verification (a resolvable commit/diff confirming before→after → `verified_git`; a client label/unresolvable SHA → `unverified`, never a proven fix); reset-state isolation prevents leaked before-run state from passing the after run (R8.7, R8.11, R8.13).
- **`test_identical_source_digest_never_verified_git` (named integration/unit test):** for any before/after pair whose `source_digest` values are **identical**, `verify_fix_evidence()` returns `fix_evidence_status = unverified` (`fix_case = reexecution_no_new_fix`) **regardless of any client-supplied label or Git SHA and regardless of `prove_fix`**. Asserts the identical-digest short-circuit guard: a proven fix (`verified_git`) is unreachable without a real source difference. This is an example/edge test that reinforces Property 29 (a genuine Fix requires server-verifiable Git evidence *and* a real source difference).
- **`test_plain_comparison_without_git_is_200_unverified` (API/integration test):** a plain `/fix-retest` comparison (`prove_fix=false`) of two equivalent, already-committed executions returns **HTTP 200** with `fix_evidence_status = unverified` and the appropriate `fix_case` — lacking Git evidence is not an error; non-equivalent manifests return **409**, unknown ids **404**, and `prove_fix=true` with a failed guard returns **200** with `proof_requested_but_unverified = true`.
- **`test_current_verdict_selection_and_immutable_history` (integration test):** after a reassessment appends a later VERIFIED row over an earlier INCONCLUSIVE row, the earlier row is byte-for-byte unchanged and the current verdict (greatest `evaluation_time`, then `seq_cutoff`, then ULID) is the appended VERIFIED row, returned by both `/executions/{id}/verdict` and MCP `get_verdict` alongside the full history.
- **Role separation:** a tool self-report can never be written as an independent Observation (distinct code paths / record types); manifest immutability (no post-insert UPDATE path).
- MCP read-only enforcement: only read tools exposed; mutation attempts rejected with the store unchanged; returned identifiers match stored identifiers (R10.2, R10.3, R10.4, R10.5).

### API contract tests

- Request/response schemas and the validation rejections: empty contract, non-measurable condition, ambiguous version binding (R1.4, R1.5, R1.8).
- Fix/retest endpoint response matrix: plain comparison without Git → **200** (`unverified` + `fix_case`); non-equivalent → **409**; unknown/missing execution id → **404**; malformed request → **400**; `prove_fix=true` with failed guard → **200** (`proof_requested_but_unverified=true`). `fix_evidence_status`, `fix_case`, and `equivalence_ok` are always present (R8.5, R8.7, R8.9, R8.13).
- `/executions/{id}/verdict` returns both the selected `current` verdict and the full immutable `history`, and documents the current-selection rule (R3, R4).

### Browser end-to-end tests

- The three-minute demo arc: False Success → Independent Verification → Spectral Investigation → Evidence → Fix → Retest → Verified Outcome.
- Spectral_View's three distinct presentations: OVERCLAIM/UNDERCLAIM evidence-backed mismatch, MATCH "no verified mismatch", NOT_ASSESSABLE "insufficient or pending" (R7.3, R7.4, R7.5).
- Verification_Finding inspection shows referenced evidence (R7.7); empty-state and PENDING-with-open-window states (R7.11, R7.12).
- Accessibility smoke checks: interactive-element labels, keyboard navigation of executions/findings/graph nodes, and reduced-motion behavior that preserves conveyed meaning (R7.13, R7.14); supplemented by a manual accessibility pass.

### Release gates

All four are blocking release gates:

- **Three-minute user journey (E2E) gate:** the full arc — Reported Success → Contradictory Verified Outcome → Spectral investigation → inspectable proof → Fix & Retest VIOLATION→VERIFIED → MCP retrieval — passes end to end in a browser E2E run.
- **Clean-clone reproduction gate:** the documented setup and demo run from a fresh clone on a machine with no paid LLM credentials and produce an Outcome_Verdict (R11.5).
- **Determinism gate:** CI asserts two clean-clone runs of the same Scenario + Outcome_Contract produce identical Outcome_Verdict values (R11.9), reinforcing Property 24.
- **No-paid-LLM gate:** CI asserts the core demonstration path completes and returns an Outcome_Verdict with no call to a paid LLM endpoint (R11.1).
