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
      sunken: '#08070d',
      base: '#0b0a12',
      raised: '#14121f',
      overlay: '#1c1930',
    },
    text: {
      primary: '#ece9f5',
      secondary: '#b4afc8',
      muted: '#8f8aa6',
    },
    border: {
      subtle: '#2e2a44',
      /** Meets 3:1 against `surface.base` for UI component boundaries. */
      strong: '#6b6590',
    },
    focus: {
      /** Visible focus ring; 3:1+ against every surface and tint. */
      ring: '#ffd166',
    },
    /** Verdict severity set. VERIFIED calm teal -> VIOLATION red. */
    verdict: {
      VERIFIED: { fg: '#4fd1a5', tint: '#1d3134' },
      VIOLATION: { fg: '#ff6b78', tint: '#3a202d' },
      PENDING: { fg: '#f2b84b', tint: '#382d26' },
      INCONCLUSIVE: { fg: '#a9b4c8', tint: '#2c2c3a' },
    } satisfies Record<Verdict, StateColor>,
    /** INDEPENDENT set: hues never reused from `verdict`. */
    alignment: {
      MATCH: { fg: '#5ab0ff', tint: '#1f2b43' },
      OVERCLAIM: { fg: '#f06bff', tint: '#372043' },
      UNDERCLAIM: { fg: '#9d8cff', tint: '#2a2643' },
      NOT_ASSESSABLE: { fg: '#d8cfa8', tint: '#333035' },
    } satisfies Record<ClaimAlignment, StateColor>,
    evidence: {
      Recorded_Fact: { fg: '#cfe3f7', tint: '#323342' },
      Deterministic_Finding: { fg: '#6fd0e0', tint: '#23303e' },
      Hypothesis: { fg: '#e0a96d', tint: '#352a2b' },
      Unknown: { fg: '#9a96b0', tint: '#292736' },
    } satisfies Record<EvidenceClassification, StateColor>,
    provenance: {
      verified: { fg: '#4fd1a5', tint: '#1d3134' },
      unverified: { fg: '#e0a96d', tint: '#352a2b' },
    } satisfies Record<'verified' | 'unverified', StateColor>,
    /** Translucent layers for the self-reported claim "ghost". */
    spectral: {
      ghostFill: 'rgba(157, 140, 255, 0.12)',
      ghostBorder: 'rgba(157, 140, 255, 0.85)',
      glow: 'rgba(240, 107, 255, 0.45)',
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
    pill: '999px',
  },
  elevation: {
    flat: 'none',
    raised: '0 1px 2px rgba(0, 0, 0, 0.6), 0 4px 12px rgba(0, 0, 0, 0.35)',
    floating: '0 8px 28px rgba(0, 0, 0, 0.6)',
  },
  font: {
    ui: "'Avenir Next', 'Segoe UI', Optima, Candara, system-ui, -apple-system, Roboto, 'Helvetica Neue', sans-serif",
    mono: "ui-monospace, 'SF Mono', 'Cascadia Mono', Menlo, Consolas, 'DejaVu Sans Mono', monospace",
  },
  type: {
    display: {
      size: '2.25rem',
      line: '1.15',
      weight: '700',
      tracking: '-0.01em',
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
