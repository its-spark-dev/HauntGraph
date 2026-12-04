import { useId } from 'react';
import type { EvidenceView, VerdictView } from '../api/types';
import { GlyphSvg } from '../design';
import { KIND_LABEL } from './evidenceIndex';
import { buildTrail } from './trail';
import './cinematic.css';

/**
 * Compact four-step trail of the stored records behind one run. Each record
 * button selects the record in the shared inspector (the same `onInspect`
 * the rest of the report uses).
 */
export function EvidenceTrail({
  label,
  evidence,
  verdict,
  onInspect,
  selectedId,
}: {
  label: string;
  evidence: EvidenceView;
  verdict: VerdictView;
  onInspect: (id: string) => void;
  selectedId: string | null;
}) {
  const headingId = useId();
  const steps = buildTrail(evidence, verdict);
  return (
    <section
      className="et"
      aria-labelledby={headingId}
      data-testid="evidence-trail"
    >
      <h3 id={headingId} className="et__title">
        Evidence trail, {label} run
      </h3>
      <p className="inv-sub">Follow the ghost&apos;s traces.</p>
      <p className="inv-meta">
        Stored records in chain order, not a proof of causation.
      </p>
      <ol className="et__list">
        {steps.map((s) => (
          <li
            key={s.id}
            className="et__step"
            data-testid={`trail-step-${s.id}`}
            data-present={s.present ? 'true' : 'false'}
          >
            <span className="et__num" aria-hidden="true">
              <GlyphSvg
                decorative
                size={16}
                spec={
                  s.present
                    ? { shape: 'circle', mark: 'dot', filled: true }
                    : { shape: 'square', mark: 'question', dashed: true }
                }
              />
              {s.number}
            </span>
            <p className="et__what">
              <span className="hg-sr-only">Step {s.number}: </span>
              {s.title}
            </p>
            <p className="et__detail">
              {s.present ? 'Stored. ' : 'Not stored. '}
              {s.detail}
            </p>
            {s.records.length > 0 ? (
              <details className="et__more">
                <summary>
                  {s.records.length === 1
                    ? 'Open record'
                    : `Open ${s.records.length} records`}
                </summary>
                <ul
                  className="et__records"
                  aria-label={`Records for step ${s.number}`}
                >
                  {s.records.map((r) => (
                    <li key={r.id}>
                      <button
                        type="button"
                        className="inv-button inv-button--quiet"
                        aria-pressed={selectedId === r.id}
                        data-testid="trail-open"
                        data-trail-record-id={r.id}
                        onClick={() => onInspect(r.id)}
                      >
                        Open {KIND_LABEL[r.kind].toLowerCase()} {r.id.slice(-6)}
                        {' · '}
                        {r.label}
                      </button>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
