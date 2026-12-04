import { useId } from 'react';
import { asAlignment, asVerdict } from '../api/guards';
import type { EvidenceView, GraphView, VerdictView } from '../api/types';
import { AlignmentBadge } from '../design';
import { Disclosure } from './Disclosure';
import { explainResult, stateMessages } from './humanize';

/**
 * The plain-language answer to "what happened in this run": one sentence,
 * the alignment in words, the Phantom_Success explanation when the stored
 * alignment is OVERCLAIM, and the few facts behind it. Every word comes from
 * the stored verdict, alignment, claim, tool invocations and observations
 * (see `explainResult`); the closed-set names stay printed verbatim.
 */
export function ResultSummary({
  label,
  verdict,
  evidence,
  graph,
}: {
  label: string;
  verdict: VerdictView;
  evidence: EvidenceView;
  graph?: GraphView;
}) {
  const headingId = useId();
  const x = explainResult(verdict, evidence, graph);
  const alignment = asAlignment(verdict.current_alignment?.alignment);
  const state = stateMessages(
    asVerdict(verdict.current_verdict?.verdict),
    alignment,
  );
  return (
    <section
      className="rs"
      aria-labelledby={headingId}
      data-testid="result-summary"
      data-alignment={alignment ?? 'none'}
      data-verdict={asVerdict(verdict.current_verdict?.verdict) ?? 'none'}
    >
      <h3 id={headingId} className="hg-sr-only">
        {label}: what happened
      </h3>
      <p className="rs__headline" data-testid="result-headline">
        {x.headline}
      </p>
      <div className="rs__explain">
        {state.alignment || state.verdict ? (
          <p className="rs__state">
            {state.alignment ? (
              <span data-testid="state-message-alignment">
                {state.alignment}
              </span>
            ) : null}
            {state.alignment && state.verdict ? ' ' : null}
            {state.verdict ? (
              <span data-testid="state-message-verdict">{state.verdict}</span>
            ) : null}
          </p>
        ) : null}
        {x.alignmentLine && alignment ? (
          <p className="rs__line">
            <AlignmentBadge alignment={alignment} size="sm" />{' '}
            <span data-testid="alignment-plain">{x.alignmentLine}</span>
          </p>
        ) : null}
        {x.phantomLine ? (
          <p className="rs__line" data-testid="phantom-explainer">
            {x.phantomLine}
          </p>
        ) : null}
      </div>
      {x.verdictLine || x.facts.length > 0 ? (
        <Disclosure
          testId="result-more"
          className="rs__more"
          summary="Facts behind this result"
        >
          {x.verdictLine ? (
            <p className="rs__line" data-testid="verdict-plain">
              {x.verdictLine}
            </p>
          ) : null}
          {x.facts.length > 0 ? (
            <ul className="rs__facts" data-testid="result-facts">
              {x.facts.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          ) : null}
        </Disclosure>
      ) : null}
    </section>
  );
}
