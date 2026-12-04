/**
 * Evidence Trail (Phase 1, P0.4): four steps built ONLY from the records
 * GET /evidence and GET /verdict returned for one execution. A step whose
 * record type is absent says so; nothing is invented. The steps follow the
 * evidence chain (report, tool attempt, independent check, verdict). They are
 * stored records in that order, not a proof of causation.
 */
import type { EvidenceView, VerdictView } from '../api/types';
import { observationPhrase } from './humanize';
import type { InspectableKind } from './evidenceIndex';
import { reportedText } from './spectral/deriveSpectral';

export type TrailStepId = 'claim' | 'tool' | 'observation' | 'verdict';

export interface TrailRecord {
  id: string;
  kind: InspectableKind;
  /** Short text naming the record for the open button. */
  label: string;
  /** Stored ordering marker, when the record has one. */
  seq: number | null;
}

export interface TrailStep {
  id: TrailStepId;
  number: number;
  present: boolean;
  title: string;
  detail: string;
  records: TrailRecord[];
}

const words = (s: string) => s.replace(/_/g, ' ');

export function buildTrail(
  evidence: EvidenceView,
  verdict: VerdictView,
): TrailStep[] {
  const bySeq = <T extends { ingestion_seq: number; id: string }>(xs: T[]) =>
    [...xs].sort((a, b) => a.ingestion_seq - b.ingestion_seq);

  const claims = bySeq(evidence.claims);
  const claim = claims[0];
  const tools = [...evidence.tool_invocations].sort(
    (a, b) =>
      a.attempt_number - b.attempt_number || a.ingestion_seq - b.ingestion_seq,
  );
  const obs = bySeq(evidence.observations);
  const lastObs = obs[obs.length - 1];
  const v = verdict.current_verdict;
  const a = verdict.current_alignment;

  const steps: TrailStep[] = [];

  steps.push(
    claim
      ? {
          id: 'claim',
          number: 1,
          present: true,
          title: `Agent reported ${reportedText(claim.reported_status)}`,
          detail:
            claims.length > 1
              ? `Self-reported, never proof. ${claims.length} claim records are stored; the first is shown.`
              : 'Self-reported, never proof.',
          records: [
            {
              id: claim.id,
              kind: 'claim',
              label: 'claim',
              seq: claim.ingestion_seq,
            },
          ],
        }
      : {
          id: 'claim',
          number: 1,
          present: false,
          title: 'No claim record was stored',
          detail: 'Nothing is inferred about what the agent reported.',
          records: [],
        },
  );

  steps.push(
    tools.length > 0
      ? {
          id: 'tool',
          number: 2,
          present: true,
          title: `Tool ${tools[0]!.tool_name}: ${tools
            .map((t) => `attempt ${t.attempt_number} ${words(t.outcome)}`)
            .join(', then ')}`,
          detail: 'Agent-side tool record. Recorded from the agent, not proof.',
          records: tools.map((t) => ({
            id: t.id,
            kind: 'tool_invocation' as const,
            label: `attempt ${t.attempt_number}, ${words(t.outcome)}`,
            seq: t.ingestion_seq,
          })),
        }
      : {
          id: 'tool',
          number: 2,
          present: false,
          title: 'No tool invocation record was stored',
          detail: 'No tool attempt is shown for this run.',
          records: [],
        },
  );

  steps.push(
    lastObs
      ? {
          id: 'observation',
          number: 3,
          present: true,
          title: observationPhrase(lastObs.observation_type),
          detail:
            obs.length > 1
              ? `${obs.length} independent observations are stored; the latest by ingestion order gives this title.`
              : 'Recorded by the independent checker, not by the agent.',
          records: obs.map((o) => ({
            id: o.id,
            kind: 'observation' as const,
            label: `${words(o.observation_type)} observation`,
            seq: o.ingestion_seq,
          })),
        }
      : {
          id: 'observation',
          number: 3,
          present: false,
          title: 'No independent observation was stored',
          detail:
            'Without an observation the verdict cannot be a violation. Nothing is inferred.',
          records: [],
        },
  );

  const vRecords: TrailRecord[] = [];
  if (v)
    vRecords.push({ id: v.id, kind: 'verdict', label: 'verdict', seq: null });
  if (a)
    vRecords.push({
      id: a.id,
      kind: 'alignment',
      label: 'alignment',
      seq: null,
    });
  steps.push(
    v
      ? {
          id: 'verdict',
          number: 4,
          present: true,
          title: `Verification engine concluded ${v.verdict}${a ? ` / ${a.alignment}` : ''}`,
          detail: a
            ? 'Verdict judged from observations only; alignment compared afterwards.'
            : 'A verdict is stored but no alignment record is.',
          records: vRecords,
        }
      : {
          id: 'verdict',
          number: 4,
          present: false,
          title: 'No verdict record was stored',
          detail: 'No outcome is inferred.',
          records: vRecords,
        },
  );
  return steps;
}
