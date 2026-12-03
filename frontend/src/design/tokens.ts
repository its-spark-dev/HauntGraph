/**
 * HauntGraph design tokens: the single source of truth.
 *
 * `tokens.css` is the CSS-custom-property projection of this object. The two
 * are kept identical by `tokens.sync.test.ts`; regenerate the CSS with
 * `npm run tokens:css` after editing values here.
 *
 * Naming rule (see `cssVarName`): the key path is joined with `-`, camelCase
 * is split into kebab-case, `_` becomes `-`, everything is lower-case and the
 * result is prefixed `--hg-`. Example:
 * `color.verdict.VERIFIED.fg` -> `--hg-color-verdict-verified-fg`.
 *
 * Direction: an evidence lab at night. Near-black indigo surfaces so the
 * self-reported "ghost" layer reads as luminous overlay; accents are bound to
 * verification state and are never the only carrier of meaning (every state
 * also has a text label and a shape glyph, see `states.ts`).
 */
import type {
  ClaimAlignment,
  EvidenceClassification,
  Verdict,
} from '../domain/types';

/** Foreground accent plus a dark tint used as the badge/panel background. */
export interface StateColor {
  /** Accent: label text, glyph and border. Passes 4.5:1 on its own tint. */
  readonly fg: string;
  /** Background tint (accent mixed 16% over `surface.raised`). */
  readonly tint: string;
}

export const tokens = {
  color: {
    surface: {
      sunken: '#05050a',
      base: '#08080f',
      raised: '#100f1b',
      overlay: '#181629',
    },
    text: {
      primary: '#eeebf8',
      secondary: '#b9b5d0',
      muted: '#948fb0',
    },
    border: {
      subtle: '#2a2742',
      /** Meets 3:1 against `surface.base` for UI component boundaries. */
      strong: '#6f6a9a',
    },
    focus: {
      /** Visible focus ring; 3:1+ against every surface and tint. */
      ring: '#ffd166',
    },
    /** Verdict severity set. VERIFIED calm teal -> VIOLATION red. */
    verdict: {
      VERIFIED: { fg: '#3fe0b5', tint: '#0f2a2c' },
      VIOLATION: { fg: '#ff7a5c', tint: '#35170f' },
      PENDING: { fg: '#e6b85c', tint: '#2d2410' },
      INCONCLUSIVE: { fg: '#b9a0c4', tint: '#252033' },
    } satisfies Record<Verdict, StateColor>,
    /** INDEPENDENT set: hues never reused from `verdict`. */
    alignment: {
      MATCH: { fg: '#7cc8ff', tint: '#10253a' },
      OVERCLAIM: { fg: '#eb78f7', tint: '#2e1238' },
      UNDERCLAIM: { fg: '#a597ff', tint: '#201c40' },
      NOT_ASSESSABLE: { fg: '#d8cfa8', tint: '#2a2720' },
    } satisfies Record<ClaimAlignment, StateColor>,
    evidence: {
      Recorded_Fact: { fg: '#cfe3f7', tint: '#22263a' },
      Deterministic_Finding: { fg: '#6fd0e0', tint: '#14283a' },
      Hypothesis: { fg: '#e0a96d', tint: '#2d2220' },
      Unknown: { fg: '#9a96b0', tint: '#1f1d30' },
    } satisfies Record<EvidenceClassification, StateColor>,
    provenance: {
      verified: { fg: '#3fe0b5', tint: '#0f2a2c' },
      unverified: { fg: '#e0a96d', tint: '#2d2220' },
    } satisfies Record<'verified' | 'unverified', StateColor>,
    /** Translucent layers for the self-reported claim "ghost". */
    spectral: {
      ghostFill: 'rgba(157, 140, 255, 0.12)',
      ghostBorder: 'rgba(157, 140, 255, 0.85)',
      glow: 'rgba(235, 120, 247, 0.4)',
      /** Decoration only (atmosphere layer); never behind text at > 8% lift. */
      haze: 'rgba(106, 77, 255, 0.14)',
      deep: 'rgba(60, 30, 140, 0.18)',
      grid: 'rgba(157, 140, 255, 0.055)',
      line: 'rgba(157, 140, 255, 0.35)',
    },
  },
  space: {
    '1': '0.25rem',
    '2': '0.5rem',
    '3': '0.75rem',
    '4': '1rem',
    '5': '1.5rem',
    '6': '2rem',
    '7': '3rem',
    '8': '4rem',
  },
  radius: {
    sm: '0.25rem',
    md: '0.5rem',
    lg: '0.875rem',
    xl: '1.125rem',
    pill: '999px',
  },
  elevation: {
    flat: 'none',
    raised:
      'inset 0 1px 0 rgba(255, 255, 255, 0.045), 0 1px 2px rgba(0, 0, 0, 0.6), 0 6px 18px rgba(0, 0, 0, 0.35)',
    floating:
      'inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 12px 36px rgba(0, 0, 0, 0.65)',
    /** Inner top highlight only, for nested surfaces. */
    inset: 'inset 0 1px 0 rgba(255, 255, 255, 0.04)',
  },
  /**
   * Three named glow strengths (geometry only). The state tint is applied at
   * the use site: `box-shadow: var(--hg-glow-soft) <glowTint(26)>`, because a
   * `var(--hg-s-fg)` inside a root token would resolve at :root, not on the
   * element that carries the state.
   */
  glow: {
    soft: '0 0 10px 0',
    medium: '0 0 16px 1px',
    strong: '0 0 28px 2px',
  },
  font: {
    ui: "'Avenir Next', 'Segoe UI', Optima, Candara, system-ui, -apple-system, Roboto, 'Helvetica Neue', sans-serif",
    serif:
      "'Iowan Old Style', 'Palatino Linotype', Palatino, 'Book Antiqua', Georgia, serif",
    mono: "ui-monospace, 'SF Mono', 'Cascadia Mono', Menlo, Consolas, 'DejaVu Sans Mono', monospace",
  },
  type: {
    display: {
      size: '2.25rem',
      line: '1.15',
      weight: '700',
      tracking: '-0.01em',
    },
    wordmark: {
      size: '1.625rem',
      line: '1.1',
      weight: '600',
      tracking: '0.34em',
    },
    title: { size: '1.375rem', line: '1.3', weight: '650', tracking: '0' },
    body: { size: '1rem', line: '1.55', weight: '400', tracking: '0' },
    label: {
      size: '0.8125rem',
      line: '1.3',
      weight: '600',
      tracking: '0.04em',
    },
    mono: { size: '0.875rem', line: '1.45', weight: '500', tracking: '0' },
  },
  motion: {
    fast: '120ms',
    base: '220ms',
    reveal: '280ms',
    slow: '600ms',
    pulse: '1800ms',
    flicker: '2400ms',
    drift: '9000ms',
  },
  z: {
    base: '0',
    overlay: '10',
    ghost: '20',
    popover: '30',
    toast: '40',
  },
  /** Min-widths. CSS media queries must use the same literal values. */
  breakpoint: {
    narrow: '480px',
    medium: '720px',
    wide: '1080px',
  },
} as const;

export type Tokens = typeof tokens;

/** `color.verdict.VERIFIED.fg` path -> `--hg-color-verdict-verified-fg`. */
export function cssVarName(path: readonly string[]): string {
  const part = (s: string) =>
    s
      .replace(/([a-z0-9])([A-Z])/g, '$1-$2')
      .replace(/_/g, '-')
      .toLowerCase();
  return `--hg-${path.map(part).join('-')}`;
}

/** Flatten the token tree into `{ '--hg-...': value }` (stable order). */
export function flattenTokens(
  node: unknown = tokens,
  path: readonly string[] = [],
  out: Record<string, string> = {},
): Record<string, string> {
  if (typeof node === 'string') {
    out[cssVarName(path)] = node;
    return out;
  }
  for (const [key, child] of Object.entries(node as Record<string, unknown>)) {
    flattenTokens(child, [...path, key], out);
  }
  return out;
}

/** CSS var reference helper, e.g. `cssVar(['color','text','primary'])`. */
export function cssVar(path: readonly string[]): string {
  return `var(${cssVarName(path)})`;
}

/** Render the `:root { ... }` block committed in `tokens.css`. */
export function renderTokensCss(): string {
  const lines = Object.entries(flattenTokens()).map(
    ([name, value]) => `  ${name}: ${value};`,
  );
  return [
    '/* GENERATED from tokens.ts by `npm run tokens:css`. Do not edit by hand;',
    '   tokens.sync.test.ts fails if this drifts from tokens.ts. */',
    ':root {',
    ...lines,
    '}',
    '',
  ].join('\n');
}
