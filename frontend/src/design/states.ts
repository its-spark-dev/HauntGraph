/**
 * Per-state presentation: label, description and glyph for every closed
 * vocabulary value the design system renders.
 *
 * Every record is typed `satisfies Record<Enum, ...>`, so adding a backend
 * enum value (after updating `domain/types.ts`) without presenting it here is
 * a COMPILE error. Colour lives in `tokens.ts`; this file carries the parts of
 * meaning that must survive without colour: the text label and the glyph
 * (outline shape + inner mark).
 */
import type {
  ClaimAlignment,
  EvidenceClassification,
  FixEvidenceStatus,
  ObservationStatus,
  ObservationType,
  ToolOutcome,
  Verdict,
} from '../domain/types';

export type ShapeKey =
  | 'circle'
  | 'square'
  | 'diamond'
  | 'hexagon'
  | 'octagon'
  | 'pentagon'
  | 'triangleUp'
  | 'triangleDown';

export type MarkKey =
  | 'check'
  | 'cross'
  | 'clock'
  | 'question'
  | 'equals'
  | 'arrowUp'
  | 'arrowDown'
  | 'waves'
  | 'lines'
  | 'crosshair'
  | 'tilde'
  | 'crack'
  | 'undo'
  | 'minus'
  | 'bang'
  | 'dot'
  | 'slash';

/** Semantic line-art icons that replace the generic shape+mark rendering. */
export type IconKey =
  | 'ghost'
  | 'jackOLantern'
  | 'rewindSpiral'
  | 'waxSeal'
  | 'shieldCheck'
  | 'pairedSigils'
  | 'archiveScroll'
  | 'runeLens';
export interface GlyphSpec {
  readonly shape: ShapeKey;
  /**
   * Optional semantic icon. `shape` and `mark` stay as the structural identity
   * (and the colour-free fallback key); the icon only changes the drawing.
   */
  readonly icon?: IconKey;
  readonly mark: MarkKey;
  /** Dashed outline = "not established / unresolved" (a pattern, not colour). */
  readonly dashed?: boolean;
  /** Solid fill = "established / counted". */
  readonly filled?: boolean;
}

export interface StatePresentation {
  /** Visible text label. Always rendered next to the glyph. */
  readonly label: string;
  /** One-sentence plain-language meaning (used as title/description). */
  readonly description: string;
  readonly glyph: GlyphSpec;
}

/** 24x24 viewBox outlines. */
export const SHAPE_PATHS: Record<ShapeKey, string> = {
  circle: 'M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20z',
  square: 'M3 3h18v18H3z',
  diamond: 'M12 1.5L22.5 12 12 22.5 1.5 12z',
  hexagon: 'M7 3h10l5 9-5 9H7l-5-9z',
  octagon: 'M8 2h8l6 6v8l-6 6H8l-6-6V8z',
  pentagon: 'M12 2l10 7.5-4 12H6l-4-12z',
  triangleUp: 'M12 2L22.5 21h-21z',
  triangleDown: 'M12 22L1.5 3h21z',
};

/** 24x24 viewBox strokes drawn inside the outline. */
export const MARK_PATHS: Record<MarkKey, string> = {
  check: 'M7 12.5l3.5 3.5L17 9',
  cross: 'M8.5 8.5l7 7M15.5 8.5l-7 7',
  clock: 'M12 7v5l3 2',
  question: 'M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01',
  equals: 'M7.5 10h9M7.5 14h9',
  arrowUp: 'M12 17V9M8.5 12.5L12 9l3.5 3.5',
  arrowDown: 'M12 7v8M8.5 11.5L12 15l3.5-3.5',
  waves: 'M5.5 10q2.2-2.4 4.2 0t4.2 0 4.2 0M5.5 14.5q2.2-2.4 4.2 0t4.2 0 4.2 0',
  lines: 'M8 9h8M8 12h8M8 15h5',
  crosshair: 'M12 7.5v9M7.5 12h9',
  tilde: 'M7 12.5q2.5-4 5 0t5 0',
  crack: 'M12.5 3.5l-2.5 5.5 3.5 3-3 4 2.5 5',
  undo: 'M9.5 8L6.5 11l3 3M6.5 11h7a3.5 3.5 0 0 1 0 7H11',
  minus: 'M7.5 12h9',
  bang: 'M12 7v6M12 16.5h.01',
  dot: 'M12 12h.01',
  slash: 'M7.5 16.5l9-9',
};

/** Scalloped wax-seal outline: 10 gentle lobes, computed once, deterministic. */
const WAX_SEAL_OUTLINE = (() => {
  const pts: string[] = [];
  for (let i = 0; i < 80; i++) {
    const t = (i / 80) * Math.PI * 2;
    const r = 9.2 + 0.9 * Math.cos(10 * t);
    pts.push(
      `${(12 + r * Math.cos(t)).toFixed(2)} ${(12 + r * Math.sin(t)).toFixed(2)}`,
    );
  }
  return `M${pts.join('L')}z`;
})();
/**
 * Icon drawings on a 24x24 grid. `outline` takes the shape styling (dashed or
 * tinted fill); `detail` is the inner line work. One stroke weight throughout.
 */
export const ICON_PATHS: Record<IconKey, { outline: string; detail: string }> =
  {
    // Ghost silhouette with a subtle "!".
    ghost: {
      outline:
        'M5 21V10.5a7 7 0 0 1 14 0V21l-2.3-1.9-2.35 1.9-2.35-1.9-2.35 1.9-2.35-1.9z',
      detail: 'M12 7.8v4M12 14.6h.01',
    },
    // Jack-o'-lantern: ribbed pumpkin, stem, notched eyes, toothed mouth.
    jackOLantern: {
      outline:
        'M12 5.2c-5.2 0-9.5 3-9.5 7.4s4.3 7.2 9.5 7.2 9.5-2.8 9.5-7.2-4.3-7.4-9.5-7.4z',
      detail:
        'M12 5.2c0-1.4.7-2.4 2-2.9M7.4 12.4l1.6-2.8 1.6 2.8zM13.4 12.4l1.6-2.8 1.6 2.8zM7.8 16l1.4 1.2 1.4-1.2 1.4 1.2 1.4-1.2 1.4 1.2 1.4-1.2',
    },
    // Rewind arrow along a ghostly spiral trace.
    rewindSpiral: {
      outline: 'M4.2 12a7.8 7.8 0 1 0 2.3-5.5',
      detail: 'M3.6 3.6v4.2h4.2M12 15.4a3.4 3.4 0 1 1 3.4-3.4M12 12h.01',
    },
    // Completed wax seal with check and two small occult ticks.
    waxSeal: {
      outline: WAX_SEAL_OUTLINE,
      detail: 'M8.4 12.4l2.5 2.5 4.8-5M12 5.6h.01M12 18.4h.01',
    },
    // Protective shield seal with a clear check.
    shieldCheck: {
      outline: 'M12 2.5l8 3v6.2c0 4.6-3.2 8.2-8 9.8-4.8-1.6-8-5.2-8-9.8V5.5z',
      detail: 'M8.2 12l2.6 2.7 5-5.2',
    },
    // Two mirrored sigil rings with a shared axis: aligned.
    pairedSigils: {
      outline: 'M8.2 5.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13z',
      detail:
        'M15.8 5.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13zM12 8.4v7.2M10.3 12h3.4',
    },
    // Sealed archive scroll: folded sheet, lines, wax dot.
    archiveScroll: {
      outline:
        'M6.5 3h8.2l4 4v13a1 1 0 0 1-1 1H6.5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z',
      detail: 'M8.5 9.5h4.5M8.5 12.5h7M14.5 17.2a1.6 1.6 0 1 0 .01 0',
    },
    // Investigative lens with a rune (derived conclusion).
    runeLens: {
      outline: 'M10.5 3.2a7.3 7.3 0 1 0 0 14.6 7.3 7.3 0 0 0 0-14.6z',
      detail: 'M15.8 15.8L21 21M10.5 13.8V7M7.8 8.8l2.7 2.4 2.7-2.4',
    },
  };

export const verdictPresentation = {
  VERIFIED: {
    label: 'Verified',
    description: 'Independent evidence satisfies every contract condition.',
    glyph: {
      shape: 'circle',
      mark: 'check',
      icon: 'shieldCheck',
      filled: true,
    },
  },
  VIOLATION: {
    label: 'Violation',
    description:
      'Authoritative independent evidence shows a contract condition failed.',
    glyph: {
      shape: 'octagon',
      mark: 'cross',
      icon: 'jackOLantern',
      filled: true,
    },
  },
  PENDING: {
    label: 'Pending',
    description: 'The verification window is still open; no final outcome yet.',
    glyph: { shape: 'hexagon', mark: 'clock', dashed: true },
  },
  INCONCLUSIVE: {
    label: 'Inconclusive',
    description:
      'Evidence is missing, conflicting or unreadable; no outcome is claimed.',
    glyph: { shape: 'diamond', mark: 'question', dashed: true },
  },
} satisfies Record<Verdict, StatePresentation>;

export const alignmentPresentation = {
  MATCH: {
    label: 'Match',
    description: 'No verified mismatch between the claim and the outcome.',
    glyph: { shape: 'square', mark: 'equals', icon: 'pairedSigils' },
  },
  OVERCLAIM: {
    label: 'Overclaim',
    description: 'The claim asserts more than the evidence verifies.',
    glyph: {
      shape: 'triangleUp',
      mark: 'arrowUp',
      icon: 'ghost',
      filled: true,
    },
  },
  UNDERCLAIM: {
    label: 'Underclaim',
    description: 'The claim asserts less than the evidence verifies.',
    glyph: { shape: 'triangleDown', mark: 'arrowDown', filled: true },
  },
  NOT_ASSESSABLE: {
    label: 'Not assessable',
    description:
      'Insufficient or pending verification; neither a match nor a contradiction.',
    glyph: { shape: 'circle', mark: 'waves', dashed: true },
  },
} satisfies Record<ClaimAlignment, StatePresentation>;

export const classificationPresentation = {
  Recorded_Fact: {
    label: 'Recorded fact',
    description: 'Stored as captured; nothing inferred.',
    glyph: {
      shape: 'square',
      mark: 'lines',
      icon: 'archiveScroll',
      filled: true,
    },
  },
  Deterministic_Finding: {
    label: 'Deterministic finding',
    description: 'Computed by the engine from recorded facts, reproducibly.',
    glyph: {
      shape: 'hexagon',
      mark: 'crosshair',
      icon: 'runeLens',
      filled: true,
    },
  },
  Hypothesis: {
    label: 'Hypothesis',
    description: 'A suggested explanation. Not a recorded fact.',
    glyph: { shape: 'pentagon', mark: 'tilde', dashed: true },
  },
  Unknown: {
    label: 'Unknown',
    description: 'Not established by any evidence. Not a recorded fact.',
    glyph: { shape: 'circle', mark: 'question', dashed: true },
  },
} satisfies Record<EvidenceClassification, StatePresentation>;

export type ProvenanceTrust = 'verified' | 'unverified';

export const provenancePresentation = {
  verified: {
    label: 'Verified provenance',
    description: 'Origin established by independent, trusted evidence.',
    glyph: { shape: 'octagon', mark: 'check', filled: true },
  },
  unverified: {
    label: 'Unverified provenance',
    description:
      'Origin rests on a label or claim that was not independently verified.',
    glyph: { shape: 'octagon', mark: 'crack', dashed: true },
  },
} satisfies Record<ProvenanceTrust, StatePresentation>;

export const toolOutcomePresentation = {
  committed: {
    label: 'Committed',
    description: 'The tool attempt completed and was kept.',
    glyph: { shape: 'square', mark: 'check', icon: 'waxSeal', filled: true },
  },
  failed: {
    label: 'Failed',
    description: 'The tool attempt reported failure.',
    glyph: { shape: 'triangleUp', mark: 'cross', filled: true },
  },
  rolled_back: {
    label: 'Rolled back',
    description: 'The tool attempt was undone before a later attempt.',
    glyph: {
      shape: 'circle',
      mark: 'undo',
      icon: 'rewindSpiral',
      dashed: true,
    },
  },
} satisfies Record<ToolOutcome, StatePresentation>;

export const observationTypePresentation = {
  positive: {
    label: 'Positive',
    description: 'Independent read that supports the condition.',
    glyph: { shape: 'circle', mark: 'check', filled: true },
  },
  provisional_negative: {
    label: 'Provisional negative',
    description:
      'Not-found read inside the open window; it cannot establish a violation.',
    glyph: { shape: 'circle', mark: 'minus', dashed: true },
  },
  authoritative_negative: {
    label: 'Authoritative negative',
    description:
      'Definitive absence; the only negative that can establish a violation.',
    glyph: { shape: 'circle', mark: 'minus', filled: true },
  },
  checker_error: {
    label: 'Checker error',
    description: 'The independent checker itself failed; no conclusion drawn.',
    glyph: { shape: 'diamond', mark: 'bang', dashed: true },
  },
} satisfies Record<ObservationType, StatePresentation>;

export const observationStatusPresentation = {
  active: {
    label: 'Active',
    description: 'Evaluated by the verdict engine.',
    glyph: { shape: 'circle', mark: 'dot', filled: true },
  },
  superseded: {
    label: 'Superseded',
    description: 'Replaced by a later observation. Kept, not evaluated.',
    glyph: { shape: 'circle', mark: 'minus', dashed: true },
  },
  absent: {
    label: 'Absent',
    description: 'Marked absent. Kept, not evaluated.',
    glyph: { shape: 'circle', mark: 'slash', dashed: true },
  },
} satisfies Record<ObservationStatus, StatePresentation>;

/** Domain registry used by `StateGlyph` and `TimelineRow`. */
export const statePresentation = {
  verdict: verdictPresentation,
  alignment: alignmentPresentation,
  classification: classificationPresentation,
  provenance: provenancePresentation,
  toolOutcome: toolOutcomePresentation,
  observationType: observationTypePresentation,
  observationStatus: observationStatusPresentation,
} as const;

export type StateDomain = keyof typeof statePresentation;

export type StateValue<D extends StateDomain> =
  keyof (typeof statePresentation)[D] & string;

/** A reference to one concrete state, e.g. `{domain:'verdict', value:'VIOLATION'}`. */
export type StateRef = {
  [D in StateDomain]: { domain: D; value: StateValue<D> };
}[StateDomain];

/** Look up a state's presentation. */
export function presentationOf(ref: StateRef): StatePresentation {
  const table = statePresentation[ref.domain] as Record<
    string,
    StatePresentation
  >;
  return table[ref.value];
}

/** Map server-verified fix evidence to the seal trust level. */
export function trustFromFixEvidence(
  status: FixEvidenceStatus,
): ProvenanceTrust {
  return status === 'verified_git' ? 'verified' : 'unverified';
}

/** Screen-reader prefix naming which vocabulary a label belongs to. */
export const domainLabel = {
  verdict: 'Verdict',
  alignment: 'Claim alignment',
  classification: 'Evidence classification',
  provenance: 'Provenance',
  toolOutcome: 'Tool outcome',
  observationType: 'Observation type',
  observationStatus: 'Observation status',
} satisfies Record<StateDomain, string>;

export type PanelVariant = 'reported-claim' | 'verified-outcome';

/** Fixed source labels: the provenance of each panel is never implied. */
export const PANEL_LABELS = {
  'reported-claim': 'Self-reported · unverified',
  'verified-outcome': 'Independently verified',
} as const satisfies Record<PanelVariant, string>;
