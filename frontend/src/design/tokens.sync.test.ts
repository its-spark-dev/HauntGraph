import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { cssVarName, flattenTokens, renderTokensCss, tokens } from './tokens';

const cssText = readFileSync(
  resolve(process.cwd(), 'src/design/tokens.css'),
  'utf8',
);

function parseCustomProps(css: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of css.matchAll(/(--hg-[\w-]+)\s*:\s*([^;]+);/g)) {
    out[m[1]] = m[2].trim().replace(/\s+/g, ' ');
  }
  return out;
}

describe('tokens.ts and tokens.css stay in sync', () => {
  const fromTs = flattenTokens();
  const fromCss = parseCustomProps(cssText);
  const norm = (v: string) => v.replace(/\s+/g, ' ').trim();

  it('every token in tokens.ts exists in tokens.css with the same value', () => {
    for (const [name, value] of Object.entries(fromTs)) {
      expect(fromCss[name], name).toBeDefined();
      expect(norm(fromCss[name]), name).toBe(norm(value));
    }
  });

  it('tokens.css declares no custom property missing from tokens.ts', () => {
    expect(Object.keys(fromCss).sort()).toEqual(Object.keys(fromTs).sort());
  });

  it('committed tokens.css matches the generator output (modulo format)', () => {
    expect(parseCustomProps(renderTokensCss())).toEqual(fromCss);
  });

  it('names custom properties predictably', () => {
    expect(cssVarName(['color', 'verdict', 'NOT_ASSESSABLE', 'fg'])).toBe(
      '--hg-color-verdict-not-assessable-fg',
    );
    expect(tokens.color.verdict.VERIFIED.fg).toBe(
      fromCss['--hg-color-verdict-verified-fg'],
    );
  });

  it('design.css media queries use the token breakpoints', () => {
    const css = readFileSync(
      resolve(process.cwd(), 'src/design/design.css'),
      'utf8',
    );
    expect(css).toContain(`@media (min-width: ${tokens.breakpoint.medium})`);
  });

  it('design.css only references defined custom properties', () => {
    const css = readFileSync(
      resolve(process.cwd(), 'src/design/design.css'),
      'utf8',
    );
    const local = new Set(
      [...css.matchAll(/(--hg-s-[\w-]+)\s*:/g)].map((m) => m[1]),
    );
    for (const m of css.matchAll(/var\((--hg-[\w-]+)\)/g)) {
      expect(m[1] in fromTs || local.has(m[1]), `${m[1]} is not defined`).toBe(
        true,
      );
    }
  });
});
