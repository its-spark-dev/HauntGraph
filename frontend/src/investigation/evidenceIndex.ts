import type {
  EvidenceView,
  ExecutionDetail,
  GraphView,
  RunManifest,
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
  manifest: RunManifest | undefined,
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
