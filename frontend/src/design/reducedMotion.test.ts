import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { metaphors } from './metaphors';

const css = readFileSync(
  resolve(process.cwd(), 'src/design/design.css'),
  'utf8',
);

/** Return the body of the first rule whose header matches `header`. */
function block(header: RegExp): string {
  const m = header.exec(css);
  if (!m) throw new Error(`no match for ${header}`);
  const start = css.indexOf('{', m.index + m[0].length - 1);
  let depth = 0;
  for (let i = start; i < css.length; i++) {
    if (css[i] === '{') depth++;
    if (css[i] === '}' && --depth === 0) return css.slice(start + 1, i);
  }
  throw new Error('unbalanced');
}

describe('reduced-motion plan', () => {
  it('disables animation under prefers-reduced-motion: reduce', () => {
    const body = block(/@media \(prefers-reduced-motion: reduce\)\s*\{/);
    expect(body).toMatch(/animation:\s*none\s*!important/);
    expect(body).toMatch(/transition:\s*none\s*!important/);
  });

  it('offers the same override through data-motion="reduced"', () => {
    const body = block(/\[data-motion='reduced'\] \*,/);
    expect(body).toMatch(/animation:\s*none\s*!important/);
  });

  it('keeps static meaning: every animated effect class also has a static pattern', () => {
    for (const [id, m] of Object.entries(metaphors)) {
      if (!m.cssClass) continue;
      const rules = [
        ...css.matchAll(new RegExp(`\\.${m.cssClass}[^{,]*\\{([^}]*)\\}`, 'g')),
      ].map((r) => r[1]);
      expect(rules.length, `${id} has CSS`).toBeGreaterThan(0);
      const joined = rules.join('\n');
      const hasAnimation = /animation:\s*hg-/.test(joined);
      expect(hasAnimation, `${id} animation flag`).toBe(m.animated);
      if (m.animated) {
        // Static pattern: a border/background/box-shadow rule independent of
        // the animation property.
        expect(joined).toMatch(/border|background|box-shadow/);
      }
    }
  });

  it('never hides glyph or label under reduced motion', () => {
    const reduced = block(/@media \(prefers-reduced-motion: reduce\)\s*\{/);
    expect(reduced).not.toMatch(/display:\s*none|visibility|opacity/);
  });
});
