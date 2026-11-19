/**
 * Field lists per API schema, used only by `api.drift.test.ts`.
 *
 * `fieldsOf<T>({...})` makes each list exhaustive at compile time: adding a field
 * to an interface in `types.ts` without listing it here is a type error, and
 * the drift test then compares the list with backend/openapi.snapshot.json.
 */
import type * as T from './types';

const fieldsOf = <Type>(
  keys: Record<keyof Type & string, 1>,
): readonly string[] => Object.keys(keys);

type OptionalKeys<Type> = {
  [K in keyof Type]-?: object extends Pick<Type, K> ? K : never;
}[keyof Type] &
  string;
const optionalOf = <Type>(
  keys: Record<OptionalKeys<Type>, 1>,
): readonly string[] => Object.keys(keys);

export const SCHEMA_FIELDS: Record<string, readonly string[]> = {
  ExecutionRef: fieldsOf<T.ExecutionRef>({
    execution_id: 1,
    report_db_identity: 1,
    scenario: 1,
    impl: 1,
    implementation_version_label: 1,
    fault: 1,
    seed: 1,
    is_fixture: 1,
    contract_id: 1,
    contract_version: 1,
    fixture_notice: 1,
  }),
  ScenarioRunRequest: fieldsOf<T.ScenarioRunRequest>({
    impl: 1,
    fault: 1,
    seed: 1,
  }),
  ExecutionDetail: fieldsOf<T.ExecutionDetail>({
    execution_id: 1,
    contract_id: 1,
    contract_version: 1,
    scenario: 1,
    implementation_version_label: 1,
    is_fixture: 1,
    start_ts: 1,
    end_ts: 1,
    report_db_identity: 1,
    clock_backing: 1,
    fixture_notice: 1,
  }),
  VerdictRecordView: fieldsOf<T.VerdictRecordView>({
    id: 1,
    verdict: 1,
    per_condition: 1,
    evaluation_time: 1,
    seq_cutoff: 1,
    recorded_at: 1,
  }),
  AlignmentRecordView: fieldsOf<T.AlignmentRecordView>({
    id: 1,
    alignment: 1,
    recorded_at: 1,
  }),
  EvaluationHistoryEntry: fieldsOf<T.EvaluationHistoryEntry>({
    id: 1,
    verdict: 1,
    per_condition: 1,
    evaluation_time: 1,
    seq_cutoff: 1,
    recorded_at: 1,
    is_current: 1,
  }),
  AlignmentHistoryEntry: fieldsOf<T.AlignmentHistoryEntry>({
    id: 1,
    alignment: 1,
    recorded_at: 1,
    is_current: 1,
  }),
  FindingView: fieldsOf<T.FindingView>({
    id: 1,
    execution_id: 1,
    kind: 1,
    classification: 1,
    condition_id: 1,
    observation_ids: 1,
    note: 1,
  }),
  VerdictView: fieldsOf<T.VerdictView>({
    execution_id: 1,
    current_verdict: 1,
    current_alignment: 1,
    evaluation_history: 1,
    alignment_history: 1,
    execution_findings: 1,
    fixture_notice: 1,
  }),
  ClaimView: fieldsOf<T.ClaimView>({
    id: 1,
    execution_id: 1,
    reported_status: 1,
    detail: 1,
    capture_ts: 1,
    ingestion_seq: 1,
    trust: 1,
  }),
  ToolInvocationView: fieldsOf<T.ToolInvocationView>({
    id: 1,
    execution_id: 1,
    tool_name: 1,
    attempt_number: 1,
    outcome: 1,
    capture_ts: 1,
    ingestion_seq: 1,
  }),
  ProvenanceView: fieldsOf<T.ProvenanceView>({
    producer_id: 1,
    source_of_truth_id: 1,
    snapshot_id: 1,
    condition_binding: 1,
    verified: 1,
  }),
  ObservationView: fieldsOf<T.ObservationView>({
    id: 1,
    execution_id: 1,
    condition_id: 1,
    source: 1,
    observation_type: 1,
    classification: 1,
    status: 1,
    is_fixture: 1,
    timestamp_trusted: 1,
    capture_ts: 1,
    ingestion_seq: 1,
    ingestion_ts: 1,
    audit_ts: 1,
    payload: 1,
    provenance: 1,
  }),
  EvidenceView: fieldsOf<T.EvidenceView>({
    execution_id: 1,
    is_fixture: 1,
    fixture_notice: 1,
    claims: 1,
    observations: 1,
    tool_invocations: 1,
    findings: 1,
  }),
  ManifestView: fieldsOf<T.ManifestView>({
    id: 1,
    execution_id: 1,
    task_identity: 1,
    contract_id: 1,
    contract_version: 1,
    logical_input_digest: 1,
    fault_config_digest: 1,
    fault_seed: 1,
    implementation_version_label: 1,
    report_db_identity: 1,
    source_digest: 1,
    change_reference: 1,
    created_at: 1,
    is_fixture: 1,
    fixture_notice: 1,
  }),
  CurrentIds: fieldsOf<T.CurrentIds>({
    verdict_record_id: 1,
    alignment_record_id: 1,
  }),
  AsOfView: fieldsOf<T.AsOfView>({
    seq: 1,
    applies_to: 1,
    excluded_kinds: 1,
    unfiltered_kinds: 1,
  }),
  GraphNode: fieldsOf<T.GraphNode>({
    id: 1,
    kind: 1,
    label: 1,
    evidence_role: 1,
    data: 1,
    is_current: 1,
    is_fixture: 1,
  }),
  GraphEdge: fieldsOf<T.GraphEdge>({
    id: 1,
    source: 1,
    target: 1,
    relation: 1,
    basis: 1,
    basis_detail: 1,
  }),
  GraphView: fieldsOf<T.GraphView>({
    execution_id: 1,
    nodes: 1,
    edges: 1,
    current: 1,
    as_of: 1,
    schema_version: 1,
    fixture_notice: 1,
  }),
  EventFlags: fieldsOf<T.EventFlags>({
    late_capture: 1,
    superseded: 1,
    untrusted_timestamp: 1,
  }),
  TimelineEvent: fieldsOf<T.TimelineEvent>({
    record_id: 1,
    kind: 1,
    evidence_role: 1,
    label: 1,
    logical_time: 1,
    time_basis: 1,
    ingestion_seq: 1,
    flags: 1,
    data: 1,
    is_current: 1,
    is_fixture: 1,
  }),
  EventOrdering: fieldsOf<T.EventOrdering>({
    primary: 1,
    tie_break: 1,
    wall_clock_used: 1,
  }),
  EventsView: fieldsOf<T.EventsView>({
    execution_id: 1,
    events: 1,
    current: 1,
    as_of: 1,
    ordering: 1,
    schema_version: 1,
    fixture_notice: 1,
  }),
  FieldMatchView: fieldsOf<T.FieldMatchView>({
    field: 1,
    before: 1,
    after: 1,
    matches: 1,
  }),
  EquivalenceView: fieldsOf<T.EquivalenceView>({
    equivalent: 1,
    field_matches: 1,
    field_details: 1,
    before_digest: 1,
    after_digest: 1,
  }),
  FixRetestSide: fieldsOf<T.FixRetestSide>({
    execution_id: 1,
    implementation_version_label: 1,
    report_db_identity: 1,
    is_fixture: 1,
    current_verdict: 1,
    current_alignment: 1,
    observation_ids: 1,
    finding_ids: 1,
  }),
  FixRetestRequest: fieldsOf<T.FixRetestRequest>({
    before_execution_id: 1,
    after_execution_id: 1,
    claimed_change_reference: 1,
    prove_fix: 1,
  }),
  FixRetestComparison: fieldsOf<T.FixRetestComparison>({
    fix_retest_id: 1,
    before_execution_id: 1,
    after_execution_id: 1,
    before: 1,
    after: 1,
    equivalence_ok: 1,
    equivalence: 1,
    source_changed: 1,
    fix_case: 1,
    fix_evidence_status: 1,
    git_confirmed: 1,
    claimed_change_reference: 1,
    reason: 1,
    proof_requested_but_unverified: 1,
    retest_outcome: 1,
    retest_gate_reason: 1,
    fixture_notice: 1,
  }),
};

/**
 * `METHOD path` pairs the client calls (checked against the snapshot), each with
 * the snapshot schema of its 200 response and, for POST, its request body.
 * `null` means the snapshot declares an anonymous object (health).
 */
export const ENDPOINT_SCHEMAS: Record<
  keyof T.ResponseTypes,
  { response: string | null; request?: string }
> = {
  'GET /health': { response: null },
  'POST /scenarios/{name}/run': {
    response: 'ExecutionRef',
    request: 'ScenarioRunRequest',
  },
  'GET /executions/{execution_id}': { response: 'ExecutionDetail' },
  'GET /executions/{execution_id}/verdict': { response: 'VerdictView' },
  'GET /executions/{execution_id}/evidence': { response: 'EvidenceView' },
  'GET /executions/{execution_id}/manifest': { response: 'ManifestView' },
  'GET /executions/{execution_id}/graph': { response: 'GraphView' },
  'GET /executions/{execution_id}/events': { response: 'EventsView' },
  'POST /fix-retest': {
    response: 'FixRetestComparison',
    request: 'FixRetestRequest',
  },
  'GET /fix-retest/{fix_retest_id}': { response: 'FixRetestComparison' },
};
/** Endpoints in the snapshot the UI deliberately does not call. */
export const UNUSED_ENDPOINTS = [
  'GET /contracts',
  'POST /contracts',
  'GET /contracts/{contract_id}',
  'GET /healthz',
] as const;
export const USED_ENDPOINTS = [
  'POST /scenarios/{name}/run',
  'GET /executions/{execution_id}',
  'GET /executions/{execution_id}/verdict',
  'GET /executions/{execution_id}/evidence',
  'GET /executions/{execution_id}/manifest',
  'GET /executions/{execution_id}/graph',
  'GET /executions/{execution_id}/events',
  'POST /fix-retest',
  'GET /fix-retest/{fix_retest_id}',
  'GET /health',
] as const;

/**
 * Fields the TS contract marks optional (`?:`), per schema. The drift test checks
 * that none of them is required by the snapshot (a defaulted response field may
 * be required in TS but optional in the snapshot), and `optionalOf` makes each
 * list exhaustive at compile time.
 */
export const OPTIONAL_FIELDS: Record<string, readonly string[]> = {
  ExecutionRef: optionalOf<T.ExecutionRef>({ fixture_notice: 1 }),
  EvidenceView: optionalOf<T.EvidenceView>({ fixture_notice: 1 }),
  ScenarioRunRequest: optionalOf<T.ScenarioRunRequest>({ fault: 1, seed: 1 }),
  ExecutionDetail: optionalOf<T.ExecutionDetail>({ fixture_notice: 1 }),
  VerdictView: optionalOf<T.VerdictView>({ fixture_notice: 1 }),
  ClaimView: optionalOf<T.ClaimView>({ trust: 1 }),
  ManifestView: optionalOf<T.ManifestView>({
    id: 1,
    source_digest: 1,
    change_reference: 1,
    fixture_notice: 1,
  }),
  GraphNode: optionalOf<T.GraphNode>({ is_current: 1, is_fixture: 1 }),
  GraphEdge: optionalOf<T.GraphEdge>({ basis: 1 }),
  GraphView: optionalOf<T.GraphView>({
    as_of: 1,
    schema_version: 1,
    fixture_notice: 1,
  }),
  EventFlags: optionalOf<T.EventFlags>({
    late_capture: 1,
    superseded: 1,
    untrusted_timestamp: 1,
  }),
  TimelineEvent: optionalOf<T.TimelineEvent>({ is_current: 1, is_fixture: 1 }),
  EventsView: optionalOf<T.EventsView>({
    as_of: 1,
    ordering: 1,
    schema_version: 1,
    fixture_notice: 1,
  }),
  FixRetestRequest: optionalOf<T.FixRetestRequest>({
    claimed_change_reference: 1,
    prove_fix: 1,
  }),
  FixRetestComparison: optionalOf<T.FixRetestComparison>({ fixture_notice: 1 }),
};

/** Snapshot schemas the UI never reads or sends (contracts API, FastAPI 422 body). */
export const UNUSED_SCHEMAS = [
  'OutcomeContract',
  'OutcomeContractCreate',
  'ConditionCreate',
  'ContractCondition',
  'Predicate',
  'PredicateCreate',
  'HTTPValidationError',
  'ValidationError',
] as const;
