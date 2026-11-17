/**
 * Closed vocabularies shared with the backend.
 *
 * SOURCE OF TRUTH:
 *   - backend/hauntgraph/models/enums.py   (all enums below except FixCase)
 *   - backend/hauntgraph/engine/git_verify.py (FixCase)
 *
 * These unions mirror the backend `Literal[...]` definitions exactly. A test
 * (`domain/enums.drift.test.ts`) parses the Python files and fails if either
 * side changes without the other. Each `*_VALUES` tuple is the runtime list
 * used by the design system to iterate every state; the union type is derived
 * from it so the two can never disagree.
 *
 * No API calls live here: this module is types and constants only.
 */

/** An Execution's self-reported outcome. */
export const REPORTED_STATUS_VALUES = [
  'success',
  'failure',
  'unknown',
  'non_terminal',
] as const;
export type ReportedStatus = (typeof REPORTED_STATUS_VALUES)[number];

/** Observation discriminator. Only `authoritative_negative` can cause VIOLATION. */
export const OBSERVATION_TYPE_VALUES = [
  'positive',
  'provisional_negative',
  'authoritative_negative',
  'checker_error',
] as const;
export type ObservationType = (typeof OBSERVATION_TYPE_VALUES)[number];

/** Lifecycle status of an Observation. */
export const OBSERVATION_STATUS_VALUES = [
  'active',
  'superseded',
  'absent',
] as const;
export type ObservationStatus = (typeof OBSERVATION_STATUS_VALUES)[number];

/** Exactly one classification per evidence item. */
export const EVIDENCE_CLASSIFICATION_VALUES = [
  'Recorded_Fact',
  'Deterministic_Finding',
  'Hypothesis',
  'Unknown',
] as const;
export type EvidenceClassification =
  (typeof EVIDENCE_CLASSIFICATION_VALUES)[number];

/** Outcome of a single tool attempt. */
export const TOOL_OUTCOME_VALUES = [
  'committed',
  'failed',
  'rolled_back',
] as const;
export type ToolOutcome = (typeof TOOL_OUTCOME_VALUES)[number];

/** What a VerificationFinding records. */
export const FINDING_KIND_VALUES = [
  'support',
  'evidence_gap',
  'checker_error',
  'conflict',
  'untrusted_timestamp',
  'conflicting_claims',
] as const;
export type FindingKind = (typeof FINDING_KIND_VALUES)[number];

/** Aggregate Outcome_Verdict for an Execution. */
export const VERDICT_VALUES = [
  'VERIFIED',
  'VIOLATION',
  'PENDING',
  'INCONCLUSIVE',
] as const;
export type Verdict = (typeof VERDICT_VALUES)[number];

/** Per-condition result inside an OutcomeVerdictRecord. */
export const PER_CONDITION_RESULT_VALUES = [
  'SATISFIED',
  'VIOLATION',
  'PENDING',
  'INCONCLUSIVE',
] as const;
export type PerConditionResult = (typeof PER_CONDITION_RESULT_VALUES)[number];

/** Alignment between the self-reported claim and the independent verdict. */
export const CLAIM_ALIGNMENT_VALUES = [
  'MATCH',
  'OVERCLAIM',
  'UNDERCLAIM',
  'NOT_ASSESSABLE',
] as const;
export type ClaimAlignment = (typeof CLAIM_ALIGNMENT_VALUES)[number];

/** Kind of change reference a Fix carries. */
export const CHANGE_REFERENCE_KIND_VALUES = ['git_sha', 'diff_hash'] as const;
export type ChangeReferenceKind = (typeof CHANGE_REFERENCE_KIND_VALUES)[number];

/** Server-verified fix evidence status. */
export const FIX_EVIDENCE_STATUS_VALUES = [
  'verified_git',
  'unverified',
] as const;
export type FixEvidenceStatus = (typeof FIX_EVIDENCE_STATUS_VALUES)[number];

/** The four distinct fix cases (backend/hauntgraph/engine/git_verify.py). */
export const FIX_CASE_VALUES = [
  'verified_development_fix',
  'existing_impls_compared',
  'recorded_historical',
  'reexecution_no_new_fix',
] as const;
export type FixCase = (typeof FIX_CASE_VALUES)[number];

/**
 * Registry used by the drift test: backend name -> frontend value list.
 * Keys are the exact Python identifiers.
 */
export const BACKEND_ENUM_REGISTRY = {
  ReportedStatus: REPORTED_STATUS_VALUES,
  ObservationType: OBSERVATION_TYPE_VALUES,
  ObservationStatus: OBSERVATION_STATUS_VALUES,
  EvidenceClassification: EVIDENCE_CLASSIFICATION_VALUES,
  ToolOutcome: TOOL_OUTCOME_VALUES,
  FindingKind: FINDING_KIND_VALUES,
  Verdict: VERDICT_VALUES,
  PerConditionResult: PER_CONDITION_RESULT_VALUES,
  ClaimAlignment: CLAIM_ALIGNMENT_VALUES,
  ChangeReferenceKind: CHANGE_REFERENCE_KIND_VALUES,
  FixEvidenceStatus: FIX_EVIDENCE_STATUS_VALUES,
  FixCase: FIX_CASE_VALUES,
} as const;
