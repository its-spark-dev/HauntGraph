/**
 * Wire types for the HauntGraph REST API.
 *
 * SOURCE OF TRUTH: backend/openapi.snapshot.json. `api.drift.test.ts` compares
 * the field lists in `schemaFields.ts` (which are type-checked against the
 * interfaces below) with the snapshot, so a backend change fails the tests.
 *
 * String-typed vocabularies (verdict, alignment, ...) are kept as `string` on
 * the wire; `guards.ts` narrows them to the closed unions in `domain/types`.
 */

export type JsonPrimitive = string | number | boolean | null;

export interface ExecutionRef {
  execution_id: string;
  report_db_identity: string;
  scenario: string;
  impl: string;
  implementation_version_label: string;
  fault: 'on' | 'off';
  seed: number;
  is_fixture: boolean;
  contract_id: string;
  contract_version: string;
  fixture_notice?: string | null;
}

export interface ScenarioRunRequest {
  impl: 'buggy' | 'corrected';
  fault?: 'on' | 'off';
  seed?: number;
}

export type ClockBacking = 'manual' | 'accelerated' | 'real_time' | 'unknown';

export interface ExecutionDetail {
  execution_id: string;
  contract_id: string;
  contract_version: string;
  scenario: string | null;
  implementation_version_label: string | null;
  is_fixture: boolean;
  start_ts: string | null;
  end_ts: string | null;
  report_db_identity: string | null;
  /**
   * Clock backing the server recorded at run time, display only. `manual`:
   * logical clock advanced arithmetically; `accelerated`: accelerated
   * laboratory clock; `real_time`: wall clock; `unknown`: not recorded.
   */
  clock_backing: ClockBacking;
  fixture_notice?: string | null;
}

export interface VerdictRecordView {
  id: string;
  verdict: string;
  per_condition: Record<string, string>;
  evaluation_time: string;
  seq_cutoff: number;
  recorded_at: string;
}

export interface AlignmentRecordView {
  id: string;
  alignment: string;
  recorded_at: string;
}

export interface EvaluationHistoryEntry {
  id: string;
  verdict: string;
  per_condition: Record<string, string>;
  evaluation_time: string;
  seq_cutoff: number;
  recorded_at: string;
  is_current: boolean;
}

export interface AlignmentHistoryEntry {
  id: string;
  alignment: string;
  recorded_at: string;
  is_current: boolean;
}

export interface FindingView {
  id: string;
  execution_id: string;
  kind: string;
  classification: string;
  condition_id: string | null;
  observation_ids: string[];
  note: string;
}

export interface VerdictView {
  execution_id: string;
  current_verdict: VerdictRecordView | null;
  current_alignment: AlignmentRecordView | null;
  evaluation_history: EvaluationHistoryEntry[];
  alignment_history: AlignmentHistoryEntry[];
  execution_findings: FindingView[];
  fixture_notice?: string | null;
}

export interface ClaimView {
  id: string;
  execution_id: string;
  reported_status: string;
  detail: Record<string, unknown>;
  capture_ts: string;
  ingestion_seq: number;
  trust?: 'untrusted_self_report';
}

export interface ToolInvocationView {
  id: string;
  execution_id: string;
  tool_name: string;
  attempt_number: number;
  outcome: string;
  capture_ts: string;
  ingestion_seq: number;
}

export interface ProvenanceView {
  producer_id: string | null;
  source_of_truth_id: string | null;
  snapshot_id: string | null;
  condition_binding: string | null;
  verified: boolean;
}

export interface ObservationView {
  id: string;
  execution_id: string;
  condition_id: string | null;
  source: string;
  observation_type: string;
  classification: string;
  status: string;
  is_fixture: boolean | null;
  timestamp_trusted: boolean;
  capture_ts: string;
  ingestion_seq: number;
  ingestion_ts: string;
  audit_ts: string | null;
  payload: Record<string, unknown>;
  provenance: ProvenanceView;
}

export interface EvidenceView {
  execution_id: string;
  is_fixture: boolean;
  fixture_notice?: string | null;
  claims: ClaimView[];
  observations: ObservationView[];
  tool_invocations: ToolInvocationView[];
  findings: FindingView[];
}

export interface ManifestView {
  id?: string;
  execution_id: string;
  task_identity: string;
  contract_id: string;
  contract_version: string;
  logical_input_digest: string;
  fault_config_digest: string;
  fault_seed: number;
  implementation_version_label: string;
  report_db_identity: string;
  source_digest?: string | null;
  change_reference?: string | null;
  created_at: string;
  is_fixture: boolean;
  fixture_notice?: string | null;
}

export type GraphEvidenceRole =
  | 'source'
  | 'reported_claim'
  | 'agent_tool_event'
  | 'independent_observation'
  | 'derived_finding'
  | 'derived_verdict'
  | 'derived_alignment';

export type GraphNodeKind =
  | 'execution'
  | 'manifest'
  | 'contract_condition'
  | 'claim'
  | 'tool_invocation'
  | 'observation'
  | 'finding'
  | 'verdict'
  | 'alignment';

export interface CurrentIds {
  verdict_record_id: string | null;
  alignment_record_id: string | null;
}

export interface AsOfView {
  seq: number;
  applies_to: string[];
  excluded_kinds: string[];
  unfiltered_kinds: string[];
}

export interface GraphNode {
  id: string;
  kind: GraphNodeKind;
  label: string;
  evidence_role: GraphEvidenceRole;
  data: Record<string, JsonPrimitive>;
  is_current?: boolean | null;
  is_fixture?: boolean | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
  basis?: 'stored_reference';
  basis_detail: string;
}

export interface GraphView {
  execution_id: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  current: CurrentIds;
  as_of?: AsOfView | null;
  schema_version?: 'hauntgraph.graph.v1';
  fixture_notice?: string | null;
}

export interface EventFlags {
  late_capture?: boolean;
  superseded?: boolean;
  untrusted_timestamp?: boolean;
}

export interface TimelineEvent {
  record_id: string;
  kind: GraphNodeKind;
  evidence_role: GraphEvidenceRole;
  label: string;
  logical_time: string;
  time_basis: 'capture_ts' | 'evaluation_time' | 'recorded_at' | 'created_at';
  ingestion_seq: number | null;
  flags: EventFlags;
  data: Record<string, JsonPrimitive>;
  is_current?: boolean | null;
  is_fixture?: boolean | null;
}

export interface EventOrdering {
  primary: 'logical_time';
  tie_break: 'record_id (ULID)';
  wall_clock_used: false;
}
export interface EventsView {
  execution_id: string;
  events: TimelineEvent[];
  current: CurrentIds;
  as_of?: AsOfView | null;
  ordering?: EventOrdering;
  schema_version?: 'hauntgraph.events.v1';
  fixture_notice?: string | null;
}

export interface FieldMatchView {
  field: string;
  before: unknown;
  after: unknown;
  matches: boolean;
}

export interface EquivalenceView {
  equivalent: boolean;
  field_matches: Record<string, boolean>;
  field_details: FieldMatchView[];
  before_digest: string;
  after_digest: string;
}

export interface FixRetestSide {
  execution_id: string;
  implementation_version_label: string | null;
  report_db_identity: string;
  is_fixture: boolean;
  current_verdict: VerdictRecordView | null;
  current_alignment: AlignmentRecordView | null;
  observation_ids: string[];
  finding_ids: string[];
}

export interface FixRetestRequest {
  before_execution_id: string;
  after_execution_id: string;
  claimed_change_reference?: string | null;
  prove_fix?: boolean;
}

export interface FixRetestComparison {
  fix_retest_id: string;
  before_execution_id: string;
  after_execution_id: string;
  before: FixRetestSide;
  after: FixRetestSide;
  equivalence_ok: boolean;
  equivalence: EquivalenceView;
  source_changed: boolean;
  fix_case: string;
  fix_evidence_status: string;
  git_confirmed: boolean;
  claimed_change_reference: string | null;
  reason: string;
  proof_requested_but_unverified: boolean;
  /** Server-computed retest gate; the UI must display it, never recompute it. */
  retest_outcome: string;
  retest_gate_reason: string;
  fixture_notice?: string | null;
}

/** Error body shape: `{"error": {"code", "message", ...}}`. */
export interface ApiErrorBody {
  error: { code: string; message: string; [extra: string]: unknown };
}

/** 409 `not_equivalent` body of POST /fix-retest: carries the field comparison. */
export interface NotEquivalentErrorBody {
  error: {
    code: 'not_equivalent';
    message: string;
    equivalence: EquivalenceView;
  };
}

/** Every successful response type, keyed by `METHOD path` (drift-tested). */
export interface ResponseTypes {
  'GET /health': { status: string };
  'POST /scenarios/{name}/run': ExecutionRef;
  'GET /executions/{execution_id}': ExecutionDetail;
  'GET /executions/{execution_id}/verdict': VerdictView;
  'GET /executions/{execution_id}/evidence': EvidenceView;
  'GET /executions/{execution_id}/manifest': ManifestView;
  'GET /executions/{execution_id}/graph': GraphView;
  'GET /executions/{execution_id}/events': EventsView;
  'POST /fix-retest': FixRetestComparison;
  'GET /fix-retest/{fix_retest_id}': FixRetestComparison;
}
