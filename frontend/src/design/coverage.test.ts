import { describe, expect, it } from 'vitest';
import {
  CLAIM_ALIGNMENT_VALUES,
  EVIDENCE_CLASSIFICATION_VALUES,
  OBSERVATION_STATUS_VALUES,
  OBSERVATION_TYPE_VALUES,
  TOOL_OUTCOME_VALUES,
  VERDICT_VALUES,
} from '../domain/types';
import { deltaE } from '../test/color';
import {
  alignmentEffect,
  hauntingIntensity,
  metaphors,
  observationStatusEffect,
  observationTypeEffect,
  toolOutcomeEffect,
  verdictEffect,
} from './metaphors';
import {
  alignmentPresentation,
  classificationPresentation,
  observationStatusPresentation,
  observationTypePresentation,
  toolOutcomePresentation,
  verdictPresentation,
  type GlyphSpec,
  type StatePresentation,
} from './states';
import { tokens } from './tokens';

const glyphOf = (p: StatePresentation): GlyphSpec => p.glyph;
const glyphKey = (p: StatePresentation) =>
  `${p.glyph.shape}|${p.glyph.mark}|${!!p.glyph.dashed}|${!!p.glyph.filled}`;

describe('every state has token, glyph, label and metaphor binding', () => {
  it.each(VERDICT_VALUES)('verdict %s', (v) => {
    expect(tokens.color.verdict[v].fg).toMatch(/^#/);
    expect(tokens.color.verdict[v].tint).toMatch(/^#/);
    expect(verdictPresentation[v].label.length).toBeGreaterThan(0);
    expect(verdictPresentation[v].glyph.shape).toBeTruthy();
    expect(hauntingIntensity[v]).toBeGreaterThanOrEqual(0);
    expect(v in verdictEffect).toBe(true);
    const bound = metaphors.hauntingIntensity.boundStates.some(
      (b) => b.enum === 'Verdict' && b.value === v,
    );
    expect(bound).toBe(true);
  });

  it.each(CLAIM_ALIGNMENT_VALUES)('alignment %s', (a) => {
    expect(tokens.color.alignment[a].fg).toMatch(/^#/);
    expect(alignmentPresentation[a].label.length).toBeGreaterThan(0);
    expect(alignmentPresentation[a].glyph.mark).toBeTruthy();
    // MATCH is explicitly effect-free (null), never missing.
    expect(a in alignmentEffect).toBe(true);
  });

  it('classification, tool outcome and observation states are all presented', () => {
    for (const c of EVIDENCE_CLASSIFICATION_VALUES) {
      expect(classificationPresentation[c].label).toBeTruthy();
      expect(tokens.color.evidence[c].fg).toMatch(/^#/);
    }
    for (const t of TOOL_OUTCOME_VALUES) {
      expect(toolOutcomePresentation[t].label).toBeTruthy();
      expect(t in toolOutcomeEffect).toBe(true);
    }
    for (const t of OBSERVATION_TYPE_VALUES) {
      expect(observationTypePresentation[t].label).toBeTruthy();
      expect(t in observationTypeEffect).toBe(true);
    }
    for (const t of OBSERVATION_STATUS_VALUES) {
      expect(observationStatusPresentation[t].label).toBeTruthy();
      expect(t in observationStatusEffect).toBe(true);
    }
  });

  it('seance pulse binds provisional_negative and PENDING; flicker binds rolled_back', () => {
    expect(metaphors.seancePulse.boundStates).toContainEqual({
      enum: 'ObservationType',
      value: 'provisional_negative',
    });
    expect(verdictEffect.PENDING).toBe('seancePulse');
    expect(toolOutcomeEffect.rolled_back).toBe('flicker');
    expect(alignmentEffect.OVERCLAIM).toBe('phantomOverlay');
    expect(alignmentEffect.NOT_ASSESSABLE).toBe('fog');
  });

  it('every metaphor has a non-motion fallback and reduced-motion note', () => {
    for (const m of Object.values(metaphors)) {
      expect(m.staticFallback.glyph).toBeTruthy();
      expect(m.staticFallback.text).toBeTruthy();
      expect(m.staticFallback.pattern).toBeTruthy();
      expect(m.reducedMotion).toBeTruthy();
      expect(m.boundStates.length).toBeGreaterThan(0);
    }
  });
});

describe('colour is never the only signal', () => {
  it('verdict accents are pairwise perceptually distinct', () => {
    for (const a of VERDICT_VALUES) {
      for (const b of VERDICT_VALUES) {
        if (a < b) {
          expect(
            deltaE(tokens.color.verdict[a].fg, tokens.color.verdict[b].fg),
            `${a} vs ${b}`,
          ).toBeGreaterThanOrEqual(40);
        }
      }
    }
  });

  it('alignment accents are pairwise distinct', () => {
    for (const a of CLAIM_ALIGNMENT_VALUES) {
      for (const b of CLAIM_ALIGNMENT_VALUES) {
        if (a < b) {
          expect(
            deltaE(tokens.color.alignment[a].fg, tokens.color.alignment[b].fg),
            `${a} vs ${b}`,
          ).toBeGreaterThanOrEqual(30);
        }
      }
    }
  });

  it('alignment accents differ from every verdict accent', () => {
    for (const a of CLAIM_ALIGNMENT_VALUES) {
      for (const v of VERDICT_VALUES) {
        expect(
          deltaE(tokens.color.alignment[a].fg, tokens.color.verdict[v].fg),
          `${a} vs ${v}`,
        ).toBeGreaterThanOrEqual(30);
      }
    }
  });

  it('each verdict has a unique label and a unique glyph', () => {
    const labels = VERDICT_VALUES.map((v) => verdictPresentation[v].label);
    const glyphs = VERDICT_VALUES.map((v) => glyphKey(verdictPresentation[v]));
    expect(new Set(labels).size).toBe(labels.length);
    expect(new Set(glyphs).size).toBe(glyphs.length);
    const shapes = VERDICT_VALUES.map(
      (v) => verdictPresentation[v].glyph.shape,
    );
    expect(new Set(shapes).size).toBe(shapes.length);
  });

  it('each alignment has a unique label and glyph, none shared with a verdict', () => {
    const labels = CLAIM_ALIGNMENT_VALUES.map(
      (a) => alignmentPresentation[a].label,
    );
    const glyphs = CLAIM_ALIGNMENT_VALUES.map((a) =>
      glyphKey(alignmentPresentation[a]),
    );
    expect(new Set(labels).size).toBe(labels.length);
    expect(new Set(glyphs).size).toBe(glyphs.length);
    const verdictMarks = new Set<string>(
      VERDICT_VALUES.map((v) => verdictPresentation[v].glyph.mark),
    );
    const verdictLabels = new Set(
      VERDICT_VALUES.map((v) => verdictPresentation[v].label),
    );
    for (const a of CLAIM_ALIGNMENT_VALUES) {
      expect(verdictMarks.has(alignmentPresentation[a].glyph.mark)).toBe(false);
      expect(verdictLabels.has(alignmentPresentation[a].label)).toBe(false);
    }
  });

  it('MATCH and NOT_ASSESSABLE differ by glyph, dash pattern and effect', () => {
    expect(glyphKey(alignmentPresentation.MATCH)).not.toBe(
      glyphKey(alignmentPresentation.NOT_ASSESSABLE),
    );
    expect(glyphOf(alignmentPresentation.MATCH).dashed).toBeFalsy();
    expect(glyphOf(alignmentPresentation.NOT_ASSESSABLE).dashed).toBe(true);
    expect(alignmentEffect.MATCH).not.toBe(alignmentEffect.NOT_ASSESSABLE);
  });

  it('Hypothesis and Unknown use a dashed glyph unlike Recorded_Fact', () => {
    expect(glyphOf(classificationPresentation.Hypothesis).dashed).toBe(true);
    expect(glyphOf(classificationPresentation.Unknown).dashed).toBe(true);
    expect(
      glyphOf(classificationPresentation.Recorded_Fact).dashed,
    ).toBeFalsy();
  });
});
