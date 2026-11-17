/**
 * Functional haunted metaphor: element -> verification-state binding.
 *
 * Rule (design.md, "Functional haunted metaphor", R7.10): a Halloween element
 * ships only if it is bound to a real verification state and changes with it.
 * Test: remove the theme and the meaning must remain. So each binding below
 * carries a NON-MOTION fallback (glyph + visible text + static pattern) that
 * is always rendered, and a reduced-motion behaviour that keeps that meaning.
 *
 * The per-state maps use `satisfies Record<Enum, ...>`: adding an enum value
 * in `domain/types.ts` without binding it here is a compile error.
 */
import type {
  ClaimAlignment,
  FixEvidenceStatus,
  ObservationStatus,
  ObservationType,
  ToolOutcome,
  Verdict,
} from '../domain/types';

export type MetaphorId =
  | 'phantomOverlay'
  | 'hauntingIntensity'
  | 'flicker'
  | 'seancePulse'
  | 'fog'
  | 'spectralHighlight'
  | 'fadingNode'
  | 'solidSeal'
  | 'crackedSeal';

/** Map of vocabulary name -> value union, used to type `boundStates`. */
interface BindableEnums {
  Verdict: Verdict;
  ClaimAlignment: ClaimAlignment;
  ToolOutcome: ToolOutcome;
  ObservationType: ObservationType;
  ObservationStatus: ObservationStatus;
  FixEvidenceStatus: FixEvidenceStatus;
}

/** A single real verification state a metaphor is bound to. */
export type BoundState = {
  [K in keyof BindableEnums]: { enum: K; value: BindableEnums[K] };
}[keyof BindableEnums];

export interface MetaphorBinding {
  /** What the visual element looks like (themed layer). */
  readonly element: string;
  /** The real states that drive it. Never empty. */
  readonly boundStates: readonly [BoundState, ...BoundState[]];
  /**
   * Always-rendered meaning that does not depend on motion or colour:
   * a glyph, visible text, and a static pattern.
   */
  readonly staticFallback: {
    readonly glyph: string;
    readonly text: string;
    readonly pattern: string;
  };
  /** CSS class (design.css) that applies the effect; null if purely static. */
  readonly cssClass: string | null;
  /** True if the effect animates when motion is allowed. */
  readonly animated: boolean;
  /** What happens under `prefers-reduced-motion` / `data-motion="reduced"`. */
  readonly reducedMotion: string;
}

export const metaphors = {
  phantomOverlay: {
    element:
      'Claimed-but-unverified Reported_State ghosted (translucent, dashed) over observed reality.',
    boundStates: [
      { enum: 'ClaimAlignment', value: 'OVERCLAIM' },
      { enum: 'ClaimAlignment', value: 'UNDERCLAIM' },
    ],
    staticFallback: {
      glyph: 'Triangle up/down + arrow (alignment glyph)',
      text: '"Self-reported · unverified" panel label and the OVERCLAIM / UNDERCLAIM badge',
      pattern: 'Dashed border with translucent violet fill',
    },
    cssClass: 'hg-fx-phantom',
    animated: true,
    reducedMotion:
      'Shimmer stops; the dashed border and translucent fill remain.',
  },
  hauntingIntensity: {
    element:
      'Ambient intensity of the verdict surface: calm for VERIFIED, strongest for VIOLATION.',
    boundStates: [
      { enum: 'Verdict', value: 'VERIFIED' },
      { enum: 'Verdict', value: 'PENDING' },
      { enum: 'Verdict', value: 'INCONCLUSIVE' },
      { enum: 'Verdict', value: 'VIOLATION' },
    ],
    staticFallback: {
      glyph: 'Verdict glyph (circle/hexagon/diamond/octagon)',
      text: 'Verdict label',
      pattern: 'Border weight steps up with intensity level 0 to 3',
    },
    cssClass: 'hg-fx-haunt',
    animated: true,
    reducedMotion:
      'Glow breathing stops; the intensity-based border weight remains.',
  },
  flicker: {
    element:
      'Repeated, unstable apparition of a ToolInvocation attempt that did not stick.',
    boundStates: [
      { enum: 'ToolOutcome', value: 'rolled_back' },
      { enum: 'ToolOutcome', value: 'failed' },
    ],
    staticFallback: {
      glyph: 'Undo-arrow (rolled back) / cross in triangle (failed)',
      text: '"Rolled back" or "Failed" label',
      pattern: 'Offset echo outline behind the row',
    },
    cssClass: 'hg-fx-flicker',
    animated: true,
    reducedMotion: 'Opacity flicker stops; the echo outline and label remain.',
  },
  seancePulse: {
    element:
      'Pulsing ring on the timeline for a read still awaiting resolution in the open window.',
    boundStates: [
      { enum: 'ObservationType', value: 'provisional_negative' },
      { enum: 'Verdict', value: 'PENDING' },
    ],
    staticFallback: {
      glyph: 'Dashed hexagon + clock (PENDING) / dashed circle + minus',
      text: '"Pending" / "Provisional negative" label',
      pattern: 'Dotted double ring',
    },
    cssClass: 'hg-fx-pulse',
    animated: true,
    reducedMotion: 'Pulse stops; the dotted ring and label remain.',
  },
  fog: {
    element:
      'Dim drifting haze for insufficient or pending verification. Visually distinct from MATCH.',
    boundStates: [{ enum: 'ClaimAlignment', value: 'NOT_ASSESSABLE' }],
    staticFallback: {
      glyph: 'Dashed circle + wave marks',
      text: '"Not assessable" label',
      pattern: 'Diagonal hatch fill (MATCH has none)',
    },
    cssClass: 'hg-fx-fog',
    animated: true,
    reducedMotion: 'Drift stops; the hatch pattern and label remain.',
  },
  spectralHighlight: {
    element:
      'Glow on the exact failing Contract_Condition and its backing Observation or Finding.',
    boundStates: [
      { enum: 'Verdict', value: 'VIOLATION' },
      { enum: 'ClaimAlignment', value: 'OVERCLAIM' },
    ],
    staticFallback: {
      glyph: 'Octagon + cross on the failing item',
      text: 'Violation label plus the condition and evidence ids',
      pattern: 'Solid thick outline (not a glow)',
    },
    cssClass: 'hg-fx-highlight',
    animated: true,
    reducedMotion: 'Glow pulse stops; the thick outline remains.',
  },
  fadingNode: {
    element: 'Translucent, faded node for evidence that no longer counts.',
    boundStates: [
      { enum: 'ObservationStatus', value: 'superseded' },
      { enum: 'ObservationStatus', value: 'absent' },
    ],
    staticFallback: {
      glyph: 'Dashed circle + minus / slash',
      text: '"Superseded" or "Absent" label',
      pattern: 'Dashed outline and reduced opacity',
    },
    cssClass: 'hg-fx-fade',
    animated: false,
    reducedMotion: 'Not animated; unchanged.',
  },
  solidSeal: {
    element: 'Solid, filled seal on verified, trusted provenance.',
    boundStates: [
      { enum: 'FixEvidenceStatus', value: 'verified_git' },
      { enum: 'Verdict', value: 'VERIFIED' },
    ],
    staticFallback: {
      glyph: 'Filled octagon + check',
      text: '"Verified provenance" label',
      pattern: 'Solid outline and fill',
    },
    cssClass: 'hg-fx-seal-solid',
    animated: false,
    reducedMotion: 'Not animated; unchanged.',
  },
  crackedSeal: {
    element: 'Cracked, dashed seal on a violation or untrusted provenance.',
    boundStates: [
      { enum: 'FixEvidenceStatus', value: 'unverified' },
      { enum: 'Verdict', value: 'VIOLATION' },
    ],
    staticFallback: {
      glyph: 'Dashed octagon + crack stroke',
      text: '"Unverified provenance" or "Violation" label',
      pattern: 'Dashed outline with crack line',
    },
    cssClass: 'hg-fx-seal-cracked',
    animated: false,
    reducedMotion: 'Not animated; unchanged.',
  },
} satisfies Record<MetaphorId, MetaphorBinding>;

/** Which effect (if any) each Verdict drives. Exhaustive by type. */
export const verdictEffect = {
  VERIFIED: 'solidSeal',
  VIOLATION: 'crackedSeal',
  PENDING: 'seancePulse',
  // Fog is reserved for NOT_ASSESSABLE so it stays distinct from MATCH.
  INCONCLUSIVE: null,
} satisfies Record<Verdict, MetaphorId | null>;

export type HauntingLevel = 0 | 1 | 2 | 3;

/** Haunting intensity by verdict severity (VERIFIED calm -> VIOLATION intense). */
export const hauntingIntensity = {
  VERIFIED: 0,
  PENDING: 1,
  INCONCLUSIVE: 2,
  VIOLATION: 3,
} satisfies Record<Verdict, HauntingLevel>;

/** Effect per ClaimAlignment. MATCH is deliberately effect-free. */
export const alignmentEffect = {
  MATCH: null,
  OVERCLAIM: 'phantomOverlay',
  UNDERCLAIM: 'phantomOverlay',
  NOT_ASSESSABLE: 'fog',
} satisfies Record<ClaimAlignment, MetaphorId | null>;

export const toolOutcomeEffect = {
  committed: null,
  failed: 'flicker',
  rolled_back: 'flicker',
} satisfies Record<ToolOutcome, MetaphorId | null>;

export const observationTypeEffect = {
  positive: null,
  provisional_negative: 'seancePulse',
  authoritative_negative: null,
  checker_error: null,
} satisfies Record<ObservationType, MetaphorId | null>;

export const observationStatusEffect = {
  active: null,
  superseded: 'fadingNode',
  absent: 'fadingNode',
} satisfies Record<ObservationStatus, MetaphorId | null>;

export const fixEvidenceEffect = {
  verified_git: 'solidSeal',
  unverified: 'crackedSeal',
} satisfies Record<FixEvidenceStatus, MetaphorId>;

/** CSS class for a metaphor id, or '' when none. */
export function effectClass(id: MetaphorId | null): string {
  return id ? (metaphors[id].cssClass ?? '') : '';
}
