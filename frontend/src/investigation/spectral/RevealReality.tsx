import { useEffect, useRef, useState } from 'react';
import {
  AlignmentBadge,
  GlyphSvg,
  VerdictBadge,
  alignmentPresentation,
} from '../../design';
import { KIND_LABEL } from '../evidenceIndex';
import type { SpectralModel } from './deriveSpectral';
import {
  REVEAL_STEP_COUNT,
  deriveReveal,
  prefersReducedMotion,
  revealRecordLinks,
} from './reveal';

const STEP_MS = 650;

/**
 * "Reveal Reality": presents already-stored evidence in five steps. Before
 * the reveal only the one-line claim vs result summary is shown. Pressing the
 * button adds one step every 650 ms; with reduced motion all five appear at
 * once. The end state is fixed, so nothing moves after it completes.
 */
export function RevealReality({
  model,
  onInspect,
  selectedId,
  onRevealed,
}: {
  model: SpectralModel;
  onInspect: (id: string) => void;
  selectedId: string | null;
  /** Called when the reader starts the reveal (a real interaction). */
  onRevealed?: () => void;
}) {
  const plan = deriveReveal(model);
  const [phase, setPhase] = useState(0);
  const timer = useRef<number | null>(null);
  const clear = () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
  };
  useEffect(() => clear, []);
  const start = () => {
    clear();
    onRevealed?.();
    if (prefersReducedMotion()) {
      setPhase(REVEAL_STEP_COUNT);
      return;
    }
    setPhase(1);
    const tick = (n: number) => {
      if (n >= REVEAL_STEP_COUNT) return;
      timer.current = window.setTimeout(() => {
        setPhase(n + 1);
        tick(n + 1);
      }, STEP_MS);
    };
    tick(1);
  };
  const done = phase >= REVEAL_STEP_COUNT;
  const links = revealRecordLinks(model);
  const glyph = model.alignment
    ? alignmentPresentation[model.alignment].glyph
    : null;
  return (
    <div
      className="rr"
      data-testid="reveal-reality"
      data-emphasis={plan.emphasis}
      data-phase={phase}
      data-complete={done ? 'true' : 'false'}
    >
      <div className="rr__bar">
        <button
          type="button"
          className="inv-button"
          data-testid="reveal-reality-button"
          onClick={start}
        >
          {phase === 0
            ? 'Reveal Reality'
            : done
              ? 'Replay Reveal Reality'
              : 'Revealing…'}
        </button>
        <p className="rr__summary" data-testid="reveal-summary">
          {glyph ? <GlyphSvg spec={glyph} size={20} decorative /> : null}{' '}
          {model.verdict ? (
            <VerdictBadge verdict={model.verdict} size="sm" />
          ) : null}{' '}
          {model.alignment ? (
            <AlignmentBadge alignment={model.alignment} size="sm" />
          ) : null}{' '}
          <span>{plan.summary}</span>
        </p>
      </div>
      {phase > 0 ? (
        <ol className="rr__steps" data-testid="reveal-steps">
          {plan.steps.slice(0, phase).map((s) => (
            <li
              key={s.id}
              className={`rr__step rr__step--${s.id}`}
              data-testid={`reveal-step-${s.id}`}
            >
              <span className="rr__stepnum">{s.number}</span>
              <span className="rr__steptitle">{s.title}</span>
              <span className="rr__steptext">{s.text}</span>
              {s.id === 'records' ? (
                <span className="rr__links">
                  {links.map((l) => (
                    <button
                      key={l.id}
                      type="button"
                      className="inv-button inv-button--quiet"
                      aria-pressed={selectedId === l.id}
                      data-reveal-record-id={l.id}
                      onClick={() => onInspect(l.id)}
                    >
                      Open {KIND_LABEL[l.kind].toLowerCase()} {l.id.slice(-6)}
                    </button>
                  ))}
                </span>
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
      <p className="hg-sr-only" role="status" data-testid="reveal-status">
        {done ? 'Reveal complete. ' + plan.summary : ''}
      </p>
    </div>
  );
}
