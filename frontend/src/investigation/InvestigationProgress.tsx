import { useId } from 'react';
import { GlyphSvg } from '../design';
import type { ProgressSource, ProgressStage } from './progress';
import './cinematic.css';

/**
 * Five-stage investigation progress. An ordered list; the current stage has
 * aria-current="step"; every stage prints a text status, so state is never
 * colour only. Stages come from `deriveProgress` (real data only).
 */
export function InvestigationProgress({
  stages,
  source,
  hasExpertViews = true,
}: {
  stages: ProgressStage[];
  source: ProgressSource;
  hasExpertViews?: boolean;
}) {
  const headingId = useId();
  const current = stages.find((s) => s.state === 'current');
  return (
    <nav
      className="ip"
      aria-labelledby={headingId}
      data-testid="investigation-progress"
      data-source={source}
    >
      <div className="ip__head">
        <h2 id={headingId} className="ip__title">
          Investigation progress
        </h2>
        <span className="ip__source" data-testid="progress-source">
          {source === 'session' ? 'Data from this session' : 'Stored record'}
        </span>
        {hasExpertViews ? (
          <a
            className="app-link ip__skip"
            href="#expert-views"
            data-testid="skip-to-expert"
            onClick={(e) => {
              e.preventDefault();
              const el = document.getElementById('expert-views');
              el?.focus({ preventScroll: true });
              el?.scrollIntoView({ block: 'start', behavior: 'auto' });
            }}
          >
            Skip to expert views
          </a>
        ) : null}
      </div>
      <ol className="ip__list">
        {stages.map((s) => (
          <li
            key={s.id}
            className="ip__stage"
            data-testid={`stage-${s.id}`}
            data-state={s.state}
            aria-current={s.state === 'current' ? 'step' : undefined}
          >
            <span className="ip__mark">
              <GlyphSvg
                decorative
                size={18}
                spec={
                  s.state === 'done'
                    ? { shape: 'circle', mark: 'check', filled: true }
                    : s.state === 'current'
                      ? { shape: 'circle', mark: 'dot' }
                      : { shape: 'circle', mark: 'dot', dashed: true }
                }
              />
              <span className="ip__num">{s.number}</span>
            </span>
            <span className="ip__name">
              {s.theme ? (
                <>
                  <span className="ip__theme" data-testid="stage-theme">
                    {s.theme}
                  </span>
                  <span className="ip__fn">{s.title}</span>
                </>
              ) : (
                s.title
              )}
            </span>
            <span className="ip__status" data-testid="stage-status">
              {s.status}
            </span>
            <span className="ip__detail">{s.detail}</span>
          </li>
        ))}
      </ol>
      {current ? (
        <p className="ip__now" aria-hidden="true" data-testid="stage-now">
          Next, stage {current.number}: {current.detail}
        </p>
      ) : null}
    </nav>
  );
}
