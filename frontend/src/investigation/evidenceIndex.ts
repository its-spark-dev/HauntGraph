import type {
  EvidenceView,
  RunManifest,
  VerdictRecordView,
  AlignmentRecordView,
} from '../api/types';

export type InspectableKind =
  | 'claim'
  | 'tool_invocation'
  | 'observation'
  | 'finding'
  | 'verdict'
  | 'alignment'
  | 'manifest';

export interface InspectableRecord {
  id: string;
  kind: InspectableKind;
  record: unknown;
}

/** Every stored record the UI can show, keyed by its stable id. */
export function indexEvidence(
  evidence: EvidenceView | undefined,
  verdict: VerdictRecordView | null | undefined,
  alignment: AlignmentRecordView | null | undefined,
  manifest: RunManifest | undefined,
): Map<string, InspectableRecord> {
  const out = new Map<string, InspectableRecord>();
  const add = (kind: InspectableKind, id: string, record: unknown) =>
    out.set(id, { id, kind, record });
  evidence?.claims.forEach((r) => add('claim', r.id, r));
  evidence?.tool_invocations.forEach((r) => add('tool_invocation', r.id, r));
  evidence?.observations.forEach((r) => add('observation', r.id, r));
  evidence?.findings.forEach((r) => add('finding', r.id, r));
  if (verdict) add('verdict', verdict.id, verdict);
  if (alignment) add('alignment', alignment.id, alignment);
  if (manifest?.id) add('manifest', manifest.id, manifest);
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
};
