import { describe, expect, it } from 'vitest';
import { composite, contrastRatio, toHex } from '../test/color';
import { tokens } from './tokens';

const { color } = tokens;
const surfaces = Object.entries(color.surface);
const textColors = Object.entries(color.text);
const stateGroups = {
  verdict: color.verdict,
  alignment: color.alignment,
  evidence: color.evidence,
  provenance: color.provenance,
} as const;

/** WCAG 2.x thresholds used here. */
const TEXT = 4.5;
const UI = 3;

describe('WCAG contrast over real token values', () => {
  it.each(
    surfaces.flatMap(([sn, sv]) =>
      textColors.map(([tn, tv]) => [`${tn} on ${sn}`, tv, sv] as const),
    ),
  )('text %s >= 4.5:1', (_name, fg, bg) => {
    expect(contrastRatio(fg, bg)).toBeGreaterThanOrEqual(TEXT);
  });

  describe.each(Object.entries(stateGroups))('%s states', (_g, group) => {
    it.each(Object.entries(group))('%s', (state, { fg, tint }) => {
      // Badge label: accent text on its own tint.
      expect(contrastRatio(fg, tint)).toBeGreaterThanOrEqual(TEXT);
      // Body text on the tint (panel/node backgrounds).
      expect(contrastRatio(color.text.primary, tint)).toBeGreaterThanOrEqual(
        TEXT,
      );
      // Accent glyph/border against the page surfaces it sits on.
      for (const s of [color.surface.base, color.surface.raised]) {
        expect(contrastRatio(fg, s)).toBeGreaterThanOrEqual(TEXT);
      }
      // Focus ring must stay visible on the tinted background.
      expect(contrastRatio(color.focus.ring, tint)).toBeGreaterThanOrEqual(UI);
      expect(state).toBeTruthy();
    });
  });

  it('component borders meet 3:1 against every surface', () => {
    for (const [, s] of surfaces) {
      expect(contrastRatio(color.border.strong, s)).toBeGreaterThanOrEqual(UI);
    }
  });

  it('focus ring meets 3:1 against every surface', () => {
    for (const [, s] of surfaces) {
      expect(contrastRatio(color.focus.ring, s)).toBeGreaterThanOrEqual(UI);
    }
  });

  it('ghost layer: text >= 4.5:1 and dashed border >= 3:1 over raised', () => {
    const ghostBg = toHex(
      composite(color.spectral.ghostFill, color.surface.raised),
    );
    expect(contrastRatio(color.text.primary, ghostBg)).toBeGreaterThanOrEqual(
      TEXT,
    );
    expect(contrastRatio(color.text.secondary, ghostBg)).toBeGreaterThanOrEqual(
      TEXT,
    );
    const ghostBorder = toHex(
      composite(color.spectral.ghostBorder, color.surface.raised),
    );
    expect(
      contrastRatio(ghostBorder, color.surface.raised),
    ).toBeGreaterThanOrEqual(UI);
  });
});
