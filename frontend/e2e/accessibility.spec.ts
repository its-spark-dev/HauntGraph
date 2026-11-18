/**
 * Accessibility of the investigation screen in a REAL browser against the real
 * backend (Task 16.1, review items D.3 to D.5): graph keyboard navigation and
 * names, automated axe checks (WCAG 2 A/AA, including colour contrast), and
 * prefers-reduced-motion.
 *
 * One buggy run, one corrected run and the fix re-test are made once (3 of the
 * 10 writes a client may send per minute), then every test reads the same
 * page state.
 */
import AxeBuilder from '@axe-core/playwright';
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

/** See the contrast test for what this computes. Returns failures and runs examined. */
async function contrastReport(p: Page, scope = 'body') {
  // Settled state: web fonts loaded and two frames painted, so text metrics and
  // computed styles are not read mid-load.
  await p.evaluate(async () => {
    await document.fonts.ready;
    await new Promise<void>((r) =>
      requestAnimationFrame(() => requestAnimationFrame(() => r())),
    );
  });
  return p.evaluate((scopeSel) => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext('2d', { willReadFrequently: true })!;
    type RGBA = [number, number, number, number];
    const parse = (css: string): RGBA => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = '#000';
      ctx.fillStyle = css;
      ctx.fillRect(0, 0, 1, 1);
      const d = ctx.getImageData(0, 0, 1, 1).data;
      // Canvas premultiplies; recover straight alpha for fully drawn pixels.
      return [d[0], d[1], d[2], d[3] / 255];
    };
    const over = (top: RGBA, below: RGBA): RGBA => {
      const a = top[3] + below[3] * (1 - top[3]);
      if (a === 0) return [0, 0, 0, 0];
      const mix = (t: number, b: number) =>
        (t * top[3] + b * below[3] * (1 - top[3])) / a;
      return [
        mix(top[0], below[0]),
        mix(top[1], below[1]),
        mix(top[2], below[2]),
        a,
      ];
    };
    const lum = ([r, g, b]: RGBA) => {
      const f = (v: number) => {
        const c = v / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const ratio = (a: RGBA, b: RGBA) => {
      const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
      return (hi + 0.05) / (lo + 0.05);
    };
    const colorTokens = (image: string): string[] =>
      image.match(/(?:rgba?|color|oklab|oklch|lab|lch|hsla?)\([^)]*\)/g) ?? [];
    const page: RGBA = [11, 10, 18, 1];
    /** Candidate backgrounds behind an element (one per worst-case gradient stop). */
    const backgrounds = (start: Element): RGBA[] => {
      const chain: Element[] = [];
      for (let e: Element | null = start; e; e = e.parentElement)
        chain.unshift(e); // root first: descendants paint over ancestors
      let layers: RGBA[] = [[0, 0, 0, 0]];
      for (const el of chain) {
        const cs = getComputedStyle(el);
        const own = parse(cs.backgroundColor);
        const stops = colorTokens(cs.backgroundImage).map(parse);
        const next: RGBA[] = [];
        for (const below of layers) {
          const bases = stops.length ? stops : [[0, 0, 0, 0] as RGBA];
          for (const stop of bases) {
            next.push(over(stop, over(own, below)));
          }
        }
        layers = next;
      }
      // Under everything: the canvas.
      layers = layers.map((l) => over(l, page));
      // Dedupe.
      return [...new Map(layers.map((l) => [l.join(','), l])).values()];
    };
    const out: string[] = [];
    const walker = document.createTreeWalker(
      document.querySelector(scopeSel) ?? document.body,
      NodeFilter.SHOW_TEXT,
    );
    const seen = new Set<Element>();
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const el = n.parentElement;
      if (!el || seen.has(el) || !n.textContent?.trim()) continue;
      seen.add(el);
      if (el.closest('script,style,[hidden],[aria-hidden="true"]')) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === 'hidden' || cs.display === 'none') continue;
      // Opacity is the WORST value the element can have, not the value at the
      // instant of sampling: an infinite opacity animation (e.g. a flicker)
      // would otherwise make the result depend on timing.
      let alpha = 1;
      for (let e: Element | null = el; e; e = e.parentElement) {
        let o = Number(getComputedStyle(e).opacity);
        for (const a of e.getAnimations()) {
          if (!(a.effect instanceof KeyframeEffect)) continue;
          for (const kf of a.effect.getKeyframes()) {
            if (kf.opacity !== undefined && kf.opacity !== null)
              o = Math.min(o, Number(kf.opacity));
          }
        }
        alpha *= o;
      }
      const svg = el instanceof SVGElement;
      const fgRaw = parse(svg ? cs.fill : cs.color);
      const fg: RGBA = [fgRaw[0], fgRaw[1], fgRaw[2], fgRaw[3] * alpha];
      let bgs = backgrounds(el);
      if (svg) {
        // Edge labels sit on a rect the library draws before the text.
        const rect2 = el
          .closest('.react-flow__edge-textwrapper')
          ?.querySelector('.react-flow__edge-textbg');
        if (rect2) {
          const fill = parse(getComputedStyle(rect2).fill);
          bgs = bgs.map((b) => over(fill, b));
        }
      }
      const size = parseFloat(cs.fontSize);
      const bold = Number(cs.fontWeight) >= 700;
      const need = size >= 24 || (bold && size >= 18.66) ? 3 : 4.5;
      const worst = Math.min(...bgs.map((bg) => ratio(over(fg, bg), bg)));
      if (worst < need) {
        const rgba = (c: RGBA) =>
          `rgba(${c.map((v, i) => (i < 3 ? Math.round(v) : +v.toFixed(2))).join(', ')})`;
        out.push(
          `${worst.toFixed(2)} < ${need} "${n.textContent?.trim().slice(0, 30)}" in ${el.tagName}.${(el.getAttribute('class') ?? '').slice(0, 40)} ` +
            `[fg ${rgba(fg)} (opacity ${alpha.toFixed(2)}), size ${size}px, bg ${bgs.map(rgba).join(' | ')}]`,
        );
      }
    }
    return { failures: out, checked: seen.size };
  }, scope);
}

test.describe.configure({ mode: 'serial' });

let page: Page;
const spectralOf = (kind: 'buggy' | 'corrected') =>
  page.getByTestId(`report-${kind}`).getByTestId('spectral-reveal');

/**
 * Wait until a report's graph renders every node and edge it declares. React
 * Flow draws edges only after measuring nodes, and re-measures (edges briefly
 * gone) whenever node objects change, e.g. after a node is selected.
 */
async function graphSettled(id: string) {
  const graph = page.getByTestId(id).getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  expect(nodes, `${id} declares its node count`).toBeGreaterThan(0);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  return { nodes, edges };
}

/**
 * Run one scenario from the page. The backend's public-demo limit allows 10
 * writes per client per minute, so repeated runs of this file (--repeat-each)
 * or a busy full suite can get a real 429; wait out the server's Retry-After and press the button
 * again rather than failing on harness pacing.
 */
async function runScenario(kind: 'buggy' | 'corrected') {
  for (let attempt = 0; ; attempt++) {
    const response = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' &&
        /\/scenarios\/[^/]+\/run$/.test(r.url()),
    );
    await page.getByTestId(`run-${kind}`).click();
    const r = await response;
    if (r.status() !== 429 || attempt >= 2) break;
    const wait = Number(r.headers()['retry-after'] ?? '60');
    await page.waitForTimeout((wait + 1) * 1000);
  }
  await expect(page.getByTestId(`report-${kind}`)).toBeVisible();
  await graphSettled(`report-${kind}`);
}

test.beforeAll(async ({ browser }) => {
  test.setTimeout(200_000);
  page = await (await browser.newContext()).newPage();
  await page.goto('/');
  await runScenario('buggy');
  await runScenario('corrected');
  await expect(page.getByTestId('difference')).toBeVisible();
  // The fix re-test comparison is a third write, made only by the explicit
  // button; it can be rate limited too.
  const difference = page.getByTestId('difference');
  const limited = difference.getByRole('alert').filter({
    hasText: 'rate limiting',
  });
  await difference.getByTestId('compare-runs').click();
  for (let attempt = 0; attempt < 3; attempt++) {
    await expect(page.getByTestId('fix-retest').or(limited)).toBeVisible({
      timeout: 15_000,
    });
    if (!(await limited.isVisible())) break;
    const seconds = Number(
      (await limited.textContent())?.match(/about (\d+) second/)?.[1] ?? '60',
    );
    await page.waitForTimeout((seconds + 1) * 1000);
    await limited.getByRole('button', { name: 'Retry' }).click();
  }
  await expect(page.getByTestId('fix-retest')).toBeVisible();
});

test.afterAll(async () => {
  await page.context().close();
});

test.describe('evidence graph', () => {
  test('every node and edge has an accessible name and is a keyboard stop', async () => {
    const graph = page
      .getByTestId('report-buggy')
      .getByTestId('evidence-graph');
    const nodes = graph.locator('.react-flow__node');
    const edges = graph.locator('.react-flow__edge');
    const nodeCount = await nodes.count();
    const edgeCount = await edges.count();
    expect(nodeCount).toBeGreaterThan(5);
    expect(edgeCount).toBeGreaterThan(5);
    // The group names the graph and says how to use it.
    await expect(graph).toHaveAttribute(
      'aria-label',
      new RegExp(`${nodeCount} nodes and ${edgeCount} edges`),
    );
    for (const loc of [nodes, edges]) {
      const names = await loc.evaluateAll((els) =>
        els.map((e) => ({
          name: e.getAttribute('aria-label') ?? '',
          tabindex: e.getAttribute('tabindex'),
        })),
      );
      for (const n of names) {
        expect(n.name.trim().length).toBeGreaterThan(3);
        expect(n.tabindex).toBe('0');
      }
    }
    // Edge names say what is related to what, using node labels, not bare ids.
    const edgeName = await edges.first().getAttribute('aria-label');
    expect(edgeName).not.toMatch(/\b[a-z]{3}_[0-9A-Z]{26}\b/);
    expect(edgeName).toMatch(/ \(.+\)$/);
  });

  test('Tab walks the graph, never traps focus, and Enter inspects a node', async () => {
    const report = page.getByTestId('report-buggy');
    const graph = report.getByTestId('evidence-graph');
    const first = graph.locator('.react-flow__node').first();
    await first.focus();
    await expect(first).toBeFocused();
    const stops = new Set<string>();
    let left = false;
    for (let i = 0; i < 80; i++) {
      await page.keyboard.press('Tab');
      const info = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        const graphEl = el?.closest('[data-testid="evidence-graph"]');
        return {
          inside: !!graphEl,
          name:
            el?.getAttribute('aria-label') ??
            el?.getAttribute('title') ??
            el?.textContent?.trim() ??
            '',
        };
      });
      if (!info.inside) {
        left = true;
        break;
      }
      expect(info.name.length, 'focused control has a name').toBeGreaterThan(0);
      stops.add(info.name);
    }
    expect(stops.size).toBeGreaterThan(5);
    expect(left, 'focus can leave the graph with Tab').toBe(true);

    // Enter on a focused observation node shows its stored record.
    const obs = graph.locator('.react-flow__node[data-id^="obs_"]').first();
    const id = await obs.getAttribute('data-id');
    await obs.focus();
    await page.keyboard.press('Enter');
    await expect(report.getByTestId('inspector-json')).toContainText(
      `"id": "${id}"`,
    );
  });

  test('a text alternative lists every node and edge', async () => {
    const report = page.getByTestId('report-buggy');
    // The previous test selected a node, which makes React Flow re-measure.
    const { nodes: nodeCount, edges: edgeCount } =
      await graphSettled('report-buggy');
    expect(edgeCount).toBeGreaterThan(0);
    const details = report.locator('details', { hasText: 'Graph as text' });
    await details.locator('summary').click();
    await expect(
      details.getByRole('list', { name: 'Graph nodes' }).getByRole('listitem'),
    ).toHaveCount(nodeCount);
    await expect(
      details
        .getByRole('list', { name: 'Graph relationships' })
        .getByRole('listitem'),
    ).toHaveCount(edgeCount);
  });
});

test.describe('comparison panels and graph roles', () => {
  test('the two panels are named regions and graph nodes carry role glyph and text', async () => {
    const report = page.getByTestId('report-buggy');
    await expect(
      report.getByRole('region', { name: 'Buggy: agent reported' }),
    ).toBeVisible();
    await expect(
      report.getByRole('region', { name: 'Buggy: independently verified' }),
    ).toBeVisible();
    // Every graph node prints its evidence role next to a decorative glyph.
    const roles = await report
      .getByTestId('evidence-graph')
      .locator('.react-flow__node .inv-node__role')
      .evaluateAll((els) =>
        els.map((e) => ({
          text: e.textContent?.trim() ?? '',
          glyph: !!e.querySelector('svg[aria-hidden="true"]'),
        })),
      );
    expect(roles.length).toBeGreaterThan(5);
    for (const r of roles) {
      expect(r.text.length).toBeGreaterThan(3);
      expect(r.glyph).toBe(true);
    }
  });

  test('the stored comparison tables have captions', async () => {
    const view = page.getByTestId('fix-retest');
    await expect(
      view.getByRole('table', { name: /Run manifest fields/ }),
    ).toBeVisible();
    await expect(
      view.getByRole('table', { name: /two compared executions/ }),
    ).toBeVisible();
  });
});

test.describe('automated checks (axe, WCAG 2 A/AA)', () => {
  test('the investigation screen has no violations, colour contrast included', async () => {
    // axe cannot resolve text colour over CSS gradients and reports those
    // elements as "incomplete" instead of checking them. Flatten the page
    // background to its LIGHTEST gradient stop (worst case for light text) and
    // the reported-claim ghost fill, so axe decides as many checks as it can.
    // Whatever it still cannot decide (SVG labels, overlapping boxes) is
    // covered by the computed-contrast test below.
    const flatten = await page.addStyleTag({
      content: `body { background-image: none !important; background-color: rgb(28, 25, 48) !important; }
                .hg-panel--reported-claim { background-image: none !important; }`,
    });
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    await flatten.evaluate((el) => el.remove());
    const summary = results.violations.map(
      (v) =>
        `${v.id}: ${v.nodes
          .slice(0, 3)
          .map((n) => n.target.join(' '))
          .join(' | ')}`,
    );
    expect(summary).toEqual([]);
  });

  test('every visible text run meets WCAG contrast (computed, worst case over gradients)', async () => {
    // Complements axe, which leaves text over gradients, overlapping boxes and
    // SVG labels undecided. For each text run: foreground = computed colour with
    // inherited opacity; background = ancestor background colours composited
    // outward from the element, taking the WORST gradient stop of any gradient
    // layer. Thresholds: 4.5:1, or 3:1 for large text (>= 24px, or >= 18.66px bold).
    for (const id of ['report-buggy', 'report-corrected'])
      await graphSettled(id);
    const { failures, checked } = await contrastReport(page);
    expect(checked, 'text runs examined').toBeGreaterThan(100);
    expect(failures, failures.join('\n')).toEqual([]);
  });

  test('the computed check detects low contrast (control)', async () => {
    await page.evaluate(() => {
      const p = document.createElement('p');
      p.id = 'contrast-control';
      p.textContent = 'low contrast control';
      p.style.color = 'rgb(60, 58, 80)';
      document.body.append(p);
    });
    const { failures } = await contrastReport(page);
    await page.evaluate(() =>
      document.getElementById('contrast-control')?.remove(),
    );
    expect(failures.some((f) => f.includes('low contrast control'))).toBe(true);
  });
});

test.describe('Spectral_View accessibility', () => {
  test('axe finds no violations in either presentation, lens revealed or hidden', async () => {
    const flatten = await page.addStyleTag({
      content: `body { background-image: none !important; background-color: rgb(28, 25, 48) !important; }
                .hg-panel--reported-claim, .spx__layer--claim, .spx__banner { background-image: none !important; }`,
    });
    for (const kind of ['buggy', 'corrected'] as const) {
      const results = await new AxeBuilder({ page })
        .include(
          `[data-testid="report-${kind}"] [data-testid="spectral-reveal"]`,
        )
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      expect(
        results.violations.map(
          (v) =>
            `${kind} ${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
        ),
      ).toEqual([]);
    }
    const toggle = spectralOf('buggy').getByRole('button', {
      name: 'Reveal Spectral_View',
    });
    await toggle.click();
    const hidden = await new AxeBuilder({ page })
      .include('[data-testid="report-buggy"] [data-testid="spectral-reveal"]')
      .withTags(['wcag2a', 'wcag2aa'])
      .analyze();
    expect(hidden.violations.map((v) => v.id)).toEqual([]);
    await toggle.click();
    await flatten.evaluate((el) => el.remove());
    await graphSettled('report-buggy');
  });
  test('every Spectral_View text run meets WCAG contrast in both presentations', async () => {
    for (const kind of ['buggy', 'corrected']) {
      await graphSettled(`report-${kind}`);
      const { failures, checked } = await contrastReport(
        page,
        `[data-testid="report-${kind}"] [data-testid="spectral-reveal"]`,
      );
      expect(checked, `${kind}: text runs examined`).toBeGreaterThan(25);
      expect(failures, failures.join('\n')).toEqual([]);
    }
  });
  test('the toggle and every revealed record are named keyboard stops; Space toggles', async () => {
    const spectral = spectralOf('buggy');
    const toggle = spectral.getByRole('button', {
      name: 'Reveal Spectral_View',
    });
    await toggle.focus();
    await page.keyboard.press('Space');
    await expect(toggle).toHaveAttribute('aria-pressed', 'false');
    await page.keyboard.press('Space');
    await expect(toggle).toHaveAttribute('aria-pressed', 'true');
    const names = await spectral.locator('button').evaluateAll((els) =>
      els.map((e) => ({
        name: (e.getAttribute('aria-label') ?? e.textContent ?? '').trim(),
        tabindex: e.tabIndex,
      })),
    );
    expect(names.length).toBeGreaterThan(8);
    for (const n of names) {
      expect(n.name.length).toBeGreaterThan(3);
      expect(n.tabindex).toBeGreaterThanOrEqual(0);
    }
    // Sections and lists inside the lens have accessible names.
    await expect(
      spectral.getByRole('list', { name: 'Contract conditions' }),
    ).toBeVisible();
    await expect(
      spectral.getByRole('list', { name: 'Spectral_View relationships' }),
    ).toBeVisible();
    await expect(
      page
        .getByTestId('report-buggy')
        .getByRole('region', { name: 'Spectral_View' }),
    ).toBeVisible();
  });
});
test.describe('timeline and evidence inspector accessibility', () => {
  const timeline = '[data-testid="report-buggy"] [data-testid="timeline"]';
  const inspector = '[data-testid="report-buggy"] [data-testid="inspector"]';

  test('the timeline is a named list; every row is a named, focusable button that Enter selects', async () => {
    const report = page.getByTestId('report-buggy');
    const list = report.getByRole('list', { name: 'Buggy evidence timeline' });
    await expect(list).toBeVisible();
    const rows = list.getByRole('listitem');
    const count = await rows.count();
    expect(count).toBeGreaterThan(5);
    const buttons = await list
      .locator('> li > .hg-timeline__main--button')
      .evaluateAll((els) =>
        els.map((e) => ({
          name: (e.textContent ?? '').trim(),
          tabindex: (e as HTMLElement).tabIndex,
          described: !!e.getAttribute('aria-describedby'),
        })),
      );
    expect(buttons).toHaveLength(count);
    for (const b of buttons) {
      expect(b.name.length).toBeGreaterThan(5);
      expect(b.tabindex).toBeGreaterThanOrEqual(0);
      expect(b.described).toBe(true);
    }
    // Tab moves from one row to the next without trapping focus.
    const first = list.locator('> li > .hg-timeline__main--button').first();
    await first.focus();
    await page.keyboard.press('Tab');
    const stillInside = await page.evaluate(
      (sel) => !!document.activeElement?.closest(sel),
      timeline,
    );
    expect(stillInside).toBe(true);
    await first.focus();
    await page.keyboard.press('Enter');
    await expect(report.getByTestId('inspector')).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(first).toBeFocused();
  });

  test('axe finds no violations in the timeline or the inspector', async () => {
    const report = page.getByTestId('report-buggy');
    await report
      .locator('[data-testid="finding"]')
      .first()
      .getByRole('button', { name: /Inspect finding/ })
      .click();
    await expect(
      report.getByTestId('inspector-observation').first(),
    ).toBeVisible();
    const flatten = await page.addStyleTag({
      content: `body { background-image: none !important; background-color: rgb(28, 25, 48) !important; }`,
    });
    for (const scope of [timeline, inspector]) {
      const results = await new AxeBuilder({ page })
        .include(scope)
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      expect(
        results.violations.map(
          (v) =>
            `${scope} ${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
        ),
      ).toEqual([]);
    }
    await flatten.evaluate((el) => el.remove());
  });

  test('every text run in the timeline and the inspector meets WCAG contrast', async () => {
    for (const [name, scope, min] of [
      ['timeline', timeline, 40],
      ['inspector', inspector, 40],
    ] as const) {
      const { failures, checked } = await contrastReport(page, scope);
      expect(checked, `${name}: text runs examined`).toBeGreaterThan(min);
      expect(failures, failures.join('\n')).toEqual([]);
    }
  });

  test('with reduced motion the timeline and inspector have no animation or transition, and selection stays visible as an outline', async () => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const report = page.getByTestId('report-buggy');
    await report
      .locator('[data-testid="timeline"] > li')
      .nth(2)
      .getByRole('button')
      .first()
      .click();
    const facts = await page.evaluate(
      ([tl, insp]) => {
        const motion: string[] = [];
        for (const el of document.querySelectorAll(
          `${tl} *, ${tl}, ${insp} *, ${insp}`,
        )) {
          const cs = getComputedStyle(el);
          if (cs.animationName !== 'none')
            motion.push(`animation ${cs.animationName} on ${el.className}`);
          if (cs.transitionDuration.split(',').some((d) => parseFloat(d) > 0))
            motion.push(`transition on ${el.className}`);
        }
        const selected = document.querySelector(
          `${tl} > li[aria-current="true"]`,
        )!;
        return {
          motion,
          running: document
            .getAnimations()
            .filter(
              (a) =>
                a.playState === 'running' &&
                (a.effect?.target as Element | null)?.closest(`${tl}, ${insp}`),
            ).length,
          selectedShadow: getComputedStyle(selected).boxShadow,
        };
      },
      [timeline, inspector],
    );
    expect(facts.motion).toEqual([]);
    expect(facts.running).toBe(0);
    expect(facts.selectedShadow).not.toBe('none');
    await page.emulateMedia({ reducedMotion: 'no-preference' });
  });
});

test.describe('reduced motion', () => {
  const activity = () =>
    page.evaluate(() => {
      const running = document
        .getAnimations()
        .filter((a) => a.playState === 'running')
        .map((a) => (a.effect?.target as Element | null)?.className ?? '');
      const selectors = [
        'button',
        '.hg-panel',
        '.spx',
        '.spx__banner',
        '.spx__layer',
        '.spx__cond',
        '.spx__record',
        '.hg-fx-highlight',
        '.inv-node',
        '.react-flow__node',
        '.react-flow__edge-path',
        '.react-flow__viewport',
        '.react-flow__controls-button',
      ];
      const motion: string[] = [];
      for (const el of document.querySelectorAll(selectors.join(','))) {
        const cs = getComputedStyle(el);
        const durations = cs.transitionDuration.split(',').map(parseFloat);
        if (cs.animationName !== 'none')
          motion.push(`animation ${cs.animationName} on ${el.className}`);
        if (durations.some((d) => d > 0))
          motion.push(`transition ${cs.transitionDuration} on ${el.className}`);
      }
      return { running, motion };
    });

  test('no running animations or transitions on key elements when reduce is set', async () => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    expect(
      await page.evaluate(
        () => matchMedia('(prefers-reduced-motion: reduce)').matches,
      ),
    ).toBe(true);
    // Hover and focus are what normally trigger transitions.
    await page.getByTestId('run-buggy').hover();
    await page.getByTestId('run-buggy').focus();
    const after = await activity();
    expect(after.running).toEqual([]);
    expect(after.motion).toEqual([]);
  });

  test('Spectral_View keeps its meaning with reduced motion: text, outline and glyph remain', async () => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const spectral = spectralOf('buggy');
    await expect(spectral.getByTestId('spectral-headline')).toHaveText(
      'Evidence-backed mismatch: OVERCLAIM',
    );
    const facts = await spectral.evaluate((root) => {
      const cond = root.querySelector('[data-spectral="highlight"]')!;
      const cs = getComputedStyle(cond);
      const banner = getComputedStyle(
        root.querySelector('[data-testid="spectral-banner"]')!,
      );
      const ghost = getComputedStyle(
        root.querySelector('[data-testid="spectral-claim-layer"]')!,
      );
      return {
        condBorder: parseFloat(cs.borderTopWidth),
        condStyle: cs.borderTopStyle,
        bannerBorder: parseFloat(banner.borderTopWidth),
        ghostStyle: ghost.borderTopStyle,
        animations: root
          .getAnimations({ subtree: true })
          .filter((a) => a.playState === 'running').length,
        glyph: !!root.querySelector('[data-testid="spectral-banner"] svg'),
      };
    });
    expect(facts.condBorder).toBeGreaterThanOrEqual(3);
    expect(facts.condStyle).toBe('solid');
    expect(facts.bannerBorder).toBeGreaterThanOrEqual(3);
    expect(facts.ghostStyle).toBe('dashed');
    expect(facts.glyph).toBe(true);
    expect(facts.animations).toBe(0);
  });
  test('the same check can fail: motion exists without the preference', async () => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    const before = await activity();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    // Guards against a check that can never see motion: with no preference the
    // page does declare transitions/animations on these elements.
    expect(before.running.length + before.motion.length).toBeGreaterThan(0);
  });
});

test.describe('before/after comparison accessibility (live)', () => {
  const diff = '[data-testid="difference"]';
  const flatten = `body { background-image: none !important; background-color: rgb(28, 25, 48) !important; }`;

  test('axe finds no violations in the live comparison', async () => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    const style = await page.addStyleTag({ content: flatten });
    const results = await new AxeBuilder({ page })
      .include(diff)
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    await style.evaluate((el) => el.remove());
    expect(
      results.violations.map(
        (v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
      ),
    ).toEqual([]);
  });

  test('every text run meets WCAG contrast, and the badges and fix label carry text', async () => {
    const { failures, checked } = await contrastReport(page, diff);
    expect(checked, 'text runs examined').toBeGreaterThan(30);
    expect(failures, failures.join('\n')).toEqual([]);
    const view = page.getByTestId('fix-retest');
    // Meaning is in text, not colour: LIVE, the laboratory-time label and the
    // unverified status are all words.
    await expect(view.getByTestId('origin-badge')).toHaveText('LIVE');
    await expect(view.getByTestId('lab-time-badge')).toHaveText(
      'Laboratory time (logical clock, deterministic)',
    );
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'unverified',
    );
  });

  test('the Compare result is reachable and named by keyboard: the open-by-id field and button', async () => {
    const field = page.getByLabel('Comparison id');
    await field.focus();
    await expect(field).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(
      page.getByRole('button', { name: 'Open stored comparison' }),
    ).toBeFocused();
  });
});

test.describe('before/after comparison accessibility (stored, opened by id)', () => {
  let stored: Page;
  const seed = JSON.parse(
    readFileSync(process.env.E2E_SEED_FILE ?? '', 'utf8'),
  ) as { fix_retest_id: string };

  test.beforeAll(async () => {
    stored = await page.context().newPage();
    await stored.goto('/');
    // Keyboard only: focus the field, type the id, press Enter.
    await stored.getByLabel('Comparison id').focus();
    await stored.keyboard.type(seed.fix_retest_id);
    await stored.keyboard.press('Enter');
    await expect(stored.getByTestId('fix-retest')).toBeVisible();
    for (const kind of ['before', 'after'])
      await graphSettledOn(stored, `report-${kind}`);
  });
  test.afterAll(async () => {
    await stored.close();
  });

  async function graphSettledOn(p: Page, id: string) {
    const graph = p.getByTestId(id).getByTestId('evidence-graph');
    const label = (await graph.getAttribute('aria-label')) ?? '';
    const [, nodes, edges] = (
      label.match(/(\d+) nodes and (\d+) edges/) ?? []
    ).map(Number);
    await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
    await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  }

  test('opening by keyboard shows the Git-verified comparison, labeled in text', async () => {
    const view = stored.getByTestId('fix-retest');
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'verified_git',
    );
    await expect(view.getByTestId('origin-badge')).toHaveText('RECORDED');
    await expect(
      stored.getByRole('heading', { name: /Git-verified development repair/ }),
    ).toBeVisible();
    await expect(
      stored.getByRole('link', { name: 'Back to the investigation' }),
    ).toBeVisible();
  });

  test('axe finds no violations on the whole stored comparison page', async () => {
    await stored.emulateMedia({ reducedMotion: 'no-preference' });
    await stored.addStyleTag({
      content: `body { background-image: none !important; background-color: rgb(28, 25, 48) !important; }
                .hg-panel--reported-claim, .spx__layer--claim, .spx__banner { background-image: none !important; }`,
    });
    const results = await new AxeBuilder({ page: stored })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    expect(
      results.violations.map(
        (v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
      ),
    ).toEqual([]);
  });

  test('every text run of the comparison meets WCAG contrast', async () => {
    const { failures, checked } = await contrastReport(
      stored,
      '[data-testid="difference"]',
    );
    expect(checked, 'text runs examined').toBeGreaterThan(30);
    expect(failures, failures.join('\n')).toEqual([]);
  });

  test('with reduced motion the comparison has no animation or transition and keeps its text', async () => {
    await stored.emulateMedia({ reducedMotion: 'reduce' });
    const facts = await stored.evaluate(() => {
      const motion: string[] = [];
      for (const el of document.querySelectorAll(
        '[data-testid="fix-retest"], [data-testid="fix-retest"] *',
      )) {
        const cs = getComputedStyle(el);
        if (cs.animationName !== 'none')
          motion.push(`animation ${cs.animationName} on ${el.className}`);
        if (cs.transitionDuration.split(',').some((d) => parseFloat(d) > 0))
          motion.push(`transition on ${el.className}`);
      }
      return {
        motion,
        running: document
          .getAnimations()
          .filter(
            (a) =>
              a.playState === 'running' &&
              (a.effect?.target as Element | null)?.closest(
                '[data-testid="fix-retest"]',
              ),
          ).length,
      };
    });
    expect(facts.motion).toEqual([]);
    expect(facts.running).toBe(0);
    await expect(
      stored.getByTestId('fix-retest').getByTestId('fix-case-heading'),
    ).toHaveText('Git-verified development repair');
    await expect(
      stored.getByTestId('fix-retest').getByTestId('lab-time-badge'),
    ).toBeVisible();
  });
});
