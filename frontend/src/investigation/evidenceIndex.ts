import type {
  EvidenceView,
  ExecutionDetail,
  GraphView,
  ManifestView,
  VerdictView,
} from '../api/types';

export type InspectableKind =
  | 'claim'
  | 'tool_invocation'
  | 'observation'
  | 'finding'
  | 'verdict'
  | 'alignment'
  | 'manifest'
  | 'execution'
  | 'contract_condition';

export interface InspectableRecord {
  id: string;
  kind: InspectableKind;
  record: unknown;
}

/**
 * Every stored record the UI can show, keyed by its stable id. Records come
 * from the per-record endpoints. Graph nodes that no per-record endpoint
 * serves here (the contract condition) are indexed from the node exactly as
 * GET /graph returned it, never from a made-up object.
 */
export function indexEvidence(
  evidence: EvidenceView | undefined,
  verdict: VerdictView | undefined,
  manifest: ManifestView | undefined,
  execution?: ExecutionDetail,
  graph?: GraphView,
): Map<string, InspectableRecord> {
  const out = new Map<string, InspectableRecord>();
  const add = (kind: InspectableKind, id: string, record: unknown) =>
    out.set(id, { id, kind, record });
  evidence?.claims.forEach((r) => add('claim', r.id, r));
  evidence?.tool_invocations.forEach((r) => add('tool_invocation', r.id, r));
  evidence?.observations.forEach((r) => add('observation', r.id, r));
  evidence?.findings.forEach((r) => add('finding', r.id, r));
  verdict?.evaluation_history.forEach((r) => add('verdict', r.id, r));
  verdict?.alignment_history.forEach((r) => add('alignment', r.id, r));
  if (verdict?.current_verdict)
    add('verdict', verdict.current_verdict.id, verdict.current_verdict);
  if (verdict?.current_alignment)
    add('alignment', verdict.current_alignment.id, verdict.current_alignment);
  if (manifest?.id) add('manifest', manifest.id, manifest);
  if (execution) add('execution', execution.execution_id, execution);
  graph?.nodes.forEach((n) => {
    if (!out.has(n.id) && n.kind === 'contract_condition') {
      add('contract_condition', n.id, n);
    }
  });
  return out;
}

export const KIND_LABEL: Record<InspectableKind, string> = {
  claim: 'Claim',
  tool_invocation: 'Tool invocation',
  observation: 'Observation',
  finding: 'Finding',
  verdict: 'Verdict record',
  alignment: 'Alignment record',
  manifest: 'Run manifest',
  execution: 'Execution',
  contract_condition: 'Contract condition (graph node)',
};

/** What each record is, in words: who produced it and how far it can be trusted. */
export const KIND_TRUST_TEXT: Record<InspectableKind, string> = {
  claim: 'Untrusted self-report: what the agent said, never proof.',
  tool_invocation:
    'Agent-side event: recorded from the agent, not independent proof.',
  observation:
    'Independent observation: recorded by the independent checker, not reported by the agent.',
  finding: 'Derived: written by the Verification_Engine from the evidence.',
  verdict: 'Derived: the Verification_Engine result, judged from observations.',
  alignment: 'Derived: the claim compared with the verdict, after the verdict.',
  manifest: 'Source record: identity of the run, written once.',
  execution: 'Source record: the run being evaluated.',
  contract_condition:
    'Source record: a postcondition declared in the contract.',
};

/**
 * Which stored time field a timeline time comes from, in words. A derived
 * record's time is when it was written or evaluated, not when a fact was
 * captured, so the two are never labeled alike.
 */
export const TIME_BASIS_TEXT: Record<
  'capture_ts' | 'evaluation_time' | 'recorded_at' | 'created_at',
  { short: string; long: string }
> = {
  capture_ts: {
    short: 'captured (capture_ts)',
    long: 'Time the fact was captured at its source.',
  },
  evaluation_time: {
    short: 'evaluated (evaluation_time)',
    long: 'Logical time the evaluation was made. A derived record, not a captured fact.',
  },
  recorded_at: {
    short: 'recorded (recorded_at)',
    long: 'Logical time the derived record was written. Not a captured fact.',
  },
  created_at: {
    short: 'created (created_at)',
    long: 'Time the record was created. Not a captured fact.',
  },
};
