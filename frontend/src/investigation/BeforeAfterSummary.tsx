import { useId } from 'react';
import { useEvidence, useFixRetest, useVerdict } from '../api/hooks';
import { asAlignment, asVerdict } from '../api/guards';
import type { EvidenceView, VerdictView } from '../api/types';
import {
  AlignmentBadge,
  GlyphSvg,
  VerdictBadge,
  toolOutcomePresentation,
} from '../design';
import type { GlyphSpec } from '../design';
import { Disclosure } from './Disclosure';
import { sideTheme } from './sideTheme';
import { presentFix } from './fixLabeling';
import { attemptsPhrase, lastObservation, observationPhrase } from './humanize';

/** Facts of one run, read only from its stored evidence and verdict. */
function sideFacts(e: EvidenceView, v: VerdictView) {
  const last = lastObservation(e.observations);
  return {
    verdict: v.current_verdict?.verdict ?? null,
    alignment: v.current_alignment?.alignment ?? null,
    attempts: attemptsPhrase(e.tool_invocations),
    tools: [...e.tool_invocations].sort(
      (a, b) => a.attempt_number - b.attempt_number,
    ),
    check: last ? observationPhrase(last.observation_type) : null,
  };
}

const OUTCOME_TEXT: Record<string, string> = {
  committed: 'committed',
  rolled_back: 'rolled back',
  failed: 'failed',
};
const OUTCOME_GLYPH: Record<string, GlyphSpec> = {
  committed: toolOutcomePresentation.committed.glyph,
  rolled_back: toolOutcomePresentation.rolled_back.glyph,
  failed: { shape: 'square', mark: 'crack', dashed: true },
};
/**
 * The attempts of one run as chips, straight from its stored tool
 * invocations. The same words are read out in the (screen-reader) fact line,
 * so the chips are decoration for sighted readers and are aria-hidden.
 */
function Attempts({ tools }: { tools: ReturnType<typeof sideFacts>['tools'] }) {
  if (tools.length === 0) return null;
  const noRetry = tools.length === 1 && tools[0].outcome !== 'committed';
  return (
    <ol className="ba__attempts" aria-hidden="true" data-testid="ba-attempts">
      {tools.map((t) => (
        <li
          key={t.id}
          className="ba__attempt"
          data-outcome={t.outcome}
          data-attempt={t.attempt_number}
        >
          <GlyphSvg
            decorative
            size={16}
            spec={
              OUTCOME_GLYPH[t.outcome] ?? {
                shape: 'square',
                mark: 'dot',
                dashed: true,
              }
            }
          />
          <span>
            Attempt {t.attempt_number}{' '}
            {OUTCOME_TEXT[t.outcome] ?? t.outcome.replace(/_/g, ' ')}
          </span>
        </li>
      ))}
      {noRetry ? (
        <li className="ba__attempt ba__attempt--none">No retry recorded</li>
      ) : null}
    </ol>
  );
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
  const theme = sideTheme(phase, verdict, alignment);
  return (
    <div
      className="ba__side"
      data-phase={phase}
      data-verdict={verdict ?? 'none'}
      data-testid={`summary-${name.toLowerCase()}`}
    >
      <p className="inv-subhead">
        {name}
        {theme ? (
          <span className="ba__theme" data-testid="ba-theme">
            {' '}
            · {theme}
          </span>
        ) : null}
      </p>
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
      <Attempts tools={facts.tools} />
      <ul className="ba__facts">
        <li className="hg-sr-only">Tool: {facts.attempts}.</li>
        {facts.check ? <li>{facts.check}.</li> : null}
      </ul>
      {phase === 'before' ? (
        <span className="ba__ghost" aria-hidden="true" />
      ) : (
        <span className="ba__seal" aria-hidden="true" />
      )}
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
      data-resolution={exposedThenVerified ? 'exposed-verified' : 'none'}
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
        <span aria-hidden="true" className="inv-beforeafter__arrow ba__beam">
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
      {stored.data && fix ? (
        <Disclosure
          testId="ba-provenance"
          summary="Equivalence and fix provenance"
          className="ba__prov"
        >
          <dl className="ba__provlist">
            <dt>fix_case</dt>
            <dd>
              <code>{stored.data.fix_case}</code>
            </dd>
            <dt>fix_evidence_status</dt>
            <dd>
              <code>{stored.data.fix_evidence_status}</code>
            </dd>
            <dt>git_confirmed</dt>
            <dd>
              <code>{String(stored.data.git_confirmed)}</code>
            </dd>
            <dt>Manifest equivalence</dt>
            <dd>
              <code>{String(stored.data.equivalence_ok)}</code> (task, contract,
              inputs, fault configuration, seed)
            </dd>
            <dt>Retest outcome</dt>
            <dd>
              <code>{stored.data.retest_outcome}</code>
            </dd>
          </dl>
          <p className="inv-meta">
            Git confirmation shows the source changed. It is not proof the
            behaviour is correct; the behavioural evidence is each run&apos;s
            independent verdict. This describes these two recorded runs against
            comparable contracts only.
          </p>
        </Disclosure>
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
