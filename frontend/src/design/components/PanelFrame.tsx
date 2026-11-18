import { useId, type ReactNode } from 'react';
import type { Verdict } from '../../domain/types';
import { PANEL_LABELS, type PanelVariant } from '../states';
import { GlyphSvg } from './StateGlyph';
import { VerdictBadge } from './VerdictBadge';

export interface PanelFrameProps {
  variant: PanelVariant;
  /** Panel heading text. */
  title: ReactNode;
  /** Heading level for the title (default 3). */
  headingLevel?: 2 | 3 | 4;
  /** Verdict to show in the header (verified-outcome only). */
  verdict?: Verdict;
  children?: ReactNode;
  className?: string;
}

/**
 * Source-labelled panel.
 * - `reported-claim`: ghosted (dashed, translucent), "Self-reported ·
 *   unverified". Bound to the phantom-overlay metaphor.
 * - `verified-outcome`: solid, "Independently verified".
 * The text label and the dashed/solid frame carry the distinction; the ghost
 * colour only reinforces it.
 */
export function PanelFrame({
  variant,
  title,
  headingLevel = 3,
  verdict,
  children,
  className,
}: PanelFrameProps) {
  const headingId = useId();
  const Heading = `h${headingLevel}` as const;
  const ghost = variant === 'reported-claim';
  return (
    <section
      className={`hg-panel hg-panel--${variant}${ghost ? ' hg-fx-phantom' : ''}${className ? ` ${className}` : ''}`}
      data-variant={variant}
      data-verdict={verdict && !ghost ? verdict : undefined}
      aria-labelledby={headingId}
    >
      <header className="hg-panel__header">
        <p className="hg-panel__source">
          <GlyphSvg
            decorative
            size={16}
            spec={
              ghost
                ? { shape: 'pentagon', mark: 'tilde', dashed: true }
                : { shape: 'octagon', mark: 'check', filled: true }
            }
          />
          <span>{PANEL_LABELS[variant]}</span>
        </p>
        <Heading id={headingId} className="hg-panel__title">
          {title}
        </Heading>
        {verdict && !ghost ? <VerdictBadge verdict={verdict} /> : null}
      </header>
      <div className="hg-panel__body">{children}</div>
    </section>
  );
}

export interface PanelSlot {
  title: ReactNode;
  children?: ReactNode;
}

export interface ClaimOutcomePanelsProps {
  reported: PanelSlot;
  verified: PanelSlot & { verdict?: Verdict };
  headingLevel?: 2 | 3 | 4;
}

/**
 * The two source-labelled panels side by side on wide screens (reported on
 * the left, verified on the right) and stacked, reported first, on narrow
 * screens. Layout is pure CSS (`.hg-split`).
 */
export function ClaimOutcomePanels({
  reported,
  verified,
  headingLevel,
}: ClaimOutcomePanelsProps) {
  return (
    <div className="hg-split">
      <PanelFrame
        variant="reported-claim"
        title={reported.title}
        headingLevel={headingLevel}
      >
        {reported.children}
      </PanelFrame>
      <PanelFrame
        variant="verified-outcome"
        title={verified.title}
        verdict={verified.verdict}
        headingLevel={headingLevel}
      >
        {verified.children}
      </PanelFrame>
    </div>
  );
}
