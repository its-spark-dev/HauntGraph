import { useId } from 'react';
import { useEvidence, useFixRetest, useVerdict } from '../api/hooks';
import { asAlignment, asVerdict } from '../api/guards';
import type { EvidenceView, VerdictView } from '../api/types';
import { AlignmentBadge, VerdictBadge } from '../design';
import { presentFix } from './fixLabeling';
import { attemptsPhrase, lastObservation, observationPhrase } from './humanize';

/** Facts of one run, read only from its stored evidence and verdict. */
function sideFacts(e: EvidenceView, v: VerdictView) {
  const last = lastObservation(e.observations);
  return {
    verdict: v.current_verdict?.verdict ?? null,
    alignment: v.current_alignment?.alignment ?? null,
    attempts: attemptsPhrase(e.tool_invocations),
    check: last ? observationPhrase(last.observation_type) : null,
  };
}

function Side({
  name,
  phase,
  facts,
}: {
  name: string;
  phase: 'before' | 'after';
  facts: ReturnType<typeof sideFacts>;
}) {
  const verdict = asVerdict(facts.verdict);
  const alignment = asAlignment(facts.alignment);
  return (
    <div
      className="ba__side"
      data-phase={phase}
      data-verdict={verdict ?? 'none'}
      data-testid={`summary-${name.toLowerCase()}`}
    >
      <p className="inv-subhead">{name}</p>
      <p>
        {verdict ? (
          <VerdictBadge verdict={verdict} size="sm" />
        ) : (
          (facts.verdict ?? 'No verdict')
        )}{' '}
        {alignment ? (
          <AlignmentBadge alignment={alignment} size="sm" />
        ) : (
          (facts.alignment ?? 'No alignment')
        )}
      </p>
      <ul className="ba__facts">
        <li>Tool: {facts.attempts}.</li>
        {facts.check ? <li>{facts.check}.</li> : null}
      </ul>
    </div>
  );
}

/**
 * Compact before/after result near the top of the page. Every line comes from
 * the two runs' stored evidence and verdicts. When a stored comparison exists
 * its fix label is the one `presentFix` derives from the server fields, so
 * `verified_git` can only appear under the existing labeling rules.
 */
export function BeforeAfterSummary({
  beforeId,
  afterId,
  names = ['Buggy', 'Corrected'],
  fixRetestId = null,
  onGoToComparison,
}: {
  beforeId: string;
  afterId: string;
  names?: readonly [string, string];
  fixRetestId?: string | null;
  onGoToComparison?: () => void;
}) {
  const headingId = useId();
  const be = useEvidence(beforeId);
  const bv = useVerdict(beforeId);
  const ae = useEvidence(afterId);
  const av = useVerdict(afterId);
  const stored = useFixRetest(fixRetestId);
  if (!be.data || !bv.data || !ae.data || !av.data) return null;
  const before = sideFacts(be.data, bv.data);
  const after = sideFacts(ae.data, av.data);
  const fix = stored.data ? presentFix(stored.data) : null;
  // Only when the two stored runs really are a contradicted claim followed by
  // a confirmed one. Names the two recorded runs; claims nothing about code.
  const exposedThenVerified =
    before.verdict === 'VIOLATION' &&
    before.alignment === 'OVERCLAIM' &&
    after.verdict === 'VERIFIED' &&
    after.alignment === 'MATCH' &&
    stored.data?.equivalence_ok !== false;
  return (
    <section
      className="ba"
      aria-labelledby={headingId}
      data-testid="before-after-summary"
    >
      <h2 id={headingId}>Before and after</h2>
      {exposedThenVerified ? (
        <p className="ba__arc" data-testid="ba-arc">
          Exposed phantom, then verified outcome: in these two runs the first
          success claim was contradicted and the second was confirmed.
        </p>
      ) : null}
      <div className="ba__pair">
        <Side name={names[0]} phase="before" facts={before} />
        <span aria-hidden="true" className="inv-beforeafter__arrow">
          →
        </span>
        <Side name={names[1]} phase="after" facts={after} />
      </div>
      {fix ? (
        <p data-testid="summary-fix-label">
          Stored comparison: <strong>{fix.heading}</strong> (fix evidence status{' '}
          <code>{fix.statusText}</code>;{' '}
          {stored.data?.equivalence_ok
            ? 'same task, contract, inputs, fault configuration and seed'
            : 'inputs differ'}
          ).
        </p>
      ) : null}
      {onGoToComparison ? (
        <button
          type="button"
          className="inv-button inv-button--quiet"
          onClick={onGoToComparison}
        >
          Go to the comparison details
        </button>
      ) : null}
    </section>
  );
}
