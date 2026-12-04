import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Atmosphere } from './components/Atmosphere';
import { StateBadge } from './components/StateBadge';
import { StateGlyph } from './components/StateGlyph';
import { ICON_PATHS, type StateRef } from './states';

/** The eight statuses that carry a semantic icon, with their visible label. */
const ICONS: [string, StateRef, string, string][] = [
  [
    'OVERCLAIM',
    { domain: 'alignment', value: 'OVERCLAIM' },
    'ghost',
    'Overclaim',
  ],
  [
    'VIOLATION',
    { domain: 'verdict', value: 'VIOLATION' },
    'jackOLantern',
    'Violation',
  ],
  [
    'ROLLED BACK',
    { domain: 'toolOutcome', value: 'rolled_back' },
    'rewindSpiral',
    'Rolled back',
  ],
  [
    'COMMITTED',
    { domain: 'toolOutcome', value: 'committed' },
    'waxSeal',
    'Committed',
  ],
  [
    'VERIFIED',
    { domain: 'verdict', value: 'VERIFIED' },
    'shieldCheck',
    'Verified',
  ],
  ['MATCH', { domain: 'alignment', value: 'MATCH' }, 'pairedSigils', 'Match'],
  [
    'RECORDED FACT',
    { domain: 'classification', value: 'Recorded_Fact' },
    'archiveScroll',
    'Recorded fact',
  ],
  [
    'DETERMINISTIC FINDING',
    { domain: 'classification', value: 'Deterministic_Finding' },
    'runeLens',
    'Deterministic finding',
  ],
];

describe('semantic icon family', () => {
  it.each(ICONS)(
    '%s renders its icon and its exact label',
    (_n, ref, icon, label) => {
      const { container } = render(<StateBadge state={ref} />);
      const svg = container.querySelector('svg')!;
      expect(svg).toHaveAttribute('data-icon', icon);
      expect(svg).toHaveAttribute('aria-hidden', 'true');
      expect(container.querySelector('.hg-badge__label')).toHaveTextContent(
        new RegExp(`^${label}$`),
      );
    },
  );
  it('a standalone StateGlyph keeps its accessible name', () => {
    render(<StateGlyph state={{ domain: 'alignment', value: 'OVERCLAIM' }} />);
    expect(screen.getByRole('img', { name: 'Overclaim' })).toBeInTheDocument();
  });
  it('icons are pairwise distinct drawings', () => {
    const keys = Object.values(ICON_PATHS).map((i) => i.outline + i.detail);
    expect(new Set(keys).size).toBe(keys.length);
    expect(Object.keys(ICON_PATHS)).toHaveLength(8);
  });
});

const css = readFileSync(
  resolve(process.cwd(), 'src/design/design.css'),
  'utf8',
);

describe('ambient ghosts', () => {
  afterEach(() => {
    delete document.body.dataset.halloween;
  });
  it('renders four decorative, unfocusable ghosts inside the aria-hidden layer', () => {
    const { container } = render(<Atmosphere />);
    expect(container.querySelector('.hg-atmosphere')).toHaveAttribute(
      'aria-hidden',
      'true',
    );
    const ghosts = screen.getAllByTestId('atmosphere-ghost');
    expect(ghosts).toHaveLength(4);
    for (const g of ghosts) {
      expect(g).toHaveAttribute('aria-hidden', 'true');
      expect(g).toHaveAttribute('focusable', 'false');
      expect(g.getAttribute('tabindex')).toBeNull();
      expect(g.closest('.hg-atmosphere')).not.toBeNull();
    }
  });
  it('is absent with ?halloween=off', () => {
    document.body.dataset.halloween = 'off';
    render(<Atmosphere />);
    expect(screen.queryAllByTestId('atmosphere-ghost')).toHaveLength(0);
  });
  it('is shown only from 1280px and animates by transform alone', () => {
    expect(css).toMatch(
      /@media \(min-width: 1280px\)\s*\{\s*\.hg-ghost\s*\{\s*display: block/,
    );
    expect(css).toMatch(/\.hg-ghost\s*\{[^}]*display: none/);
    expect(css).toMatch(/\.hg-ghost\s*\{[^}]*pointer-events: none/);
    const kf =
      /@keyframes hg-ghost-float\s*\{([\s\S]*?\}\s*)\}\s*(?=\[data-halloween)/.exec(
        css,
      );
    expect(kf).not.toBeNull();
    expect(kf![1]).not.toMatch(/opacity|filter|left|top|width|height/);
  });
});
