/**
 * Reveal Reality (Phase 1, P0.3): the five-step sequence is derived from the
 * stored SpectralModel only. Pure and deterministic; no random, no clock.
 */
import type { SpectralModel } from './deriveSpectral';
import { reportedText } from './deriveSpectral';

export type RevealEmphasis =
  | 'interference' // OVERCLAIM
  | 'inverse' // UNDERCLAIM
  | 'calm' // MATCH
  | 'uncertain' // NOT_ASSESSABLE (pending, inconclusive, missing claim)
  | 'none';

export interface RevealStep {
  id: 'claim' | 'observations' | 'contradiction' | 'verdict' | 'records';
  number: number;
  title: string;
  text: string;
}

export interface RevealPlan {
  emphasis: RevealEmphasis;
  steps: RevealStep[];
  /** Always-visible one-line claim vs result, shown before any reveal. */
  summary: string;
}

export const REVEAL_STEP_COUNT = 5;

export function deriveReveal(m: SpectralModel): RevealPlan {
  const claimed = m.claimedStatus ? reportedText(m.claimedStatus) : null;
  const verdict = m.verdict ?? 'no verdict';
  const alignment = m.alignment ?? 'no alignment';
  const obs = m.backing.filter((b) => b.kind === 'observation');
  const emphasis: RevealEmphasis =
    m.alignment === 'OVERCLAIM'
      ? 'interference'
      : m.alignment === 'UNDERCLAIM'
        ? 'inverse'
        : m.alignment === 'MATCH'
          ? 'calm'
          : m.alignment === 'NOT_ASSESSABLE'
            ? 'uncertain'
            : 'none';

  const contradiction =
    emphasis === 'interference'
      ? `Contradiction: the agent claimed ${claimed ?? 'something'}, but independent evidence shows ${verdict}.`
      : emphasis === 'inverse'
        ? `Mismatch the other way: the agent claimed ${claimed ?? 'something'}, but independent evidence shows ${verdict}. More was achieved than reported.`
        : emphasis === 'calm'
          ? `No contradiction: the claim (${claimed}) and the independent verdict (${verdict}) agree.`
          : `Not decisive: ${m.notAssessableReason ?? 'no alignment was recorded.'} This is neither a match nor a contradiction.`;

  return {
    emphasis,
    summary: `Claimed ${claimed ?? 'nothing'}. Independent verdict ${verdict}. Alignment ${alignment}.`,
    steps: [
      {
        id: 'claim',
        number: 1,
        title: 'The claim (Ghost layer, untrusted)',
        text: claimed
          ? `The agent reported ${claimed}. This is a self-report, never proof.`
          : 'No claim was recorded.',
      },
      {
        id: 'observations',
        number: 2,
        title: 'Independent observations',
        text:
          obs.length === 0
            ? 'No independent observation is stored for this run.'
            : `${obs.length} independent observation${obs.length === 1 ? '' : 's'} recorded by the checker, not by the agent.`,
      },
      {
        id: 'contradiction',
        number: 3,
        title:
          emphasis === 'interference' || emphasis === 'inverse'
            ? 'Where they disagree'
            : emphasis === 'calm'
              ? 'Where they agree'
              : 'What cannot be decided',
        text: contradiction,
      },
      {
        id: 'verdict',
        number: 4,
        title: 'Independent verdict and claim alignment',
        text: `Verdict ${verdict}, judged from observations only. Alignment ${alignment}, compared afterwards.`,
      },
      {
        id: 'records',
        number: 5,
        title: 'The stored records behind it',
        text: 'Open any record below to read it in the Evidence inspector.',
      },
    ],
  };
}

/** Records offered by step 5, each a real id from the model. */
export function revealRecordLinks(m: SpectralModel) {
  const out: {
    id: string;
    kind: 'claim' | 'observation' | 'verdict' | 'alignment';
    label: string;
  }[] = [];
  if (m.claim) out.push({ id: m.claim.id, kind: 'claim', label: 'claim' });
  for (const b of m.backing)
    if (b.kind === 'observation')
      out.push({ id: b.id, kind: 'observation', label: 'observation' });
  if (m.verdictRecordId)
    out.push({ id: m.verdictRecordId, kind: 'verdict', label: 'verdict' });
  if (m.alignmentRecordId)
    out.push({
      id: m.alignmentRecordId,
      kind: 'alignment',
      label: 'alignment',
    });
  return out;
}

export function prefersReducedMotion(): boolean {
  if (typeof document !== 'undefined') {
    const d = document.documentElement;
    if (d.closest('[data-motion="reduced"]')) return true;
    if (document.querySelector('[data-motion="reduced"]')) return true;
  }
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}
