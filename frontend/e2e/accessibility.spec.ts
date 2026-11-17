/**
 * Accessibility of the investigation screen in a REAL browser against the real
 * backend (Task 16.1, review items D.3 to D.5): graph keyboard navigation and
 * names, automated axe checks (WCAG 2 A/AA, including colour contrast), and
 * prefers-reduced-motion.
 *
 * One buggy and one corrected run are made once (2 of the 10 writes a client
 * may send per minute), then every test reads the same page state.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/** See the contrast test for what this computes. Returns failures and runs examined. */
async function contrastReport(p: Page) {
  return p.evaluate(() => {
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
      document.body,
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
      let alpha = 1;
      for (let e: Element | null = el; e; e = e.parentElement)
        alpha *= Number(getComputedStyle(e).opacity);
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
        out.push(
          `${worst.toFixed(2)} < ${need} "${n.textContent?.trim().slice(0, 30)}" in ${el.tagName}.${(el.getAttribute('class') ?? '').slice(0, 40)}`,
        );
      }
    }
    return { failures: out, checked: seen.size };
  });
}

test.describe.configure({ mode: 'serial' });

let page: Page;

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  await page.goto('/');
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await expect(
    page.getByTestId('report-buggy').locator('.react-flow__node').first(),
  ).toBeVisible();
  await page.getByTestId('run-corrected').click();
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await expect(
    page.getByTestId('report-corrected').locator('.react-flow__node').first(),
  ).toBeVisible();
  await expect(page.getByTestId('difference')).toBeVisible();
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
    const graph = report.getByTestId('evidence-graph');
    const nodeCount = await graph.locator('.react-flow__node').count();
    const edgeCount = await graph.locator('.react-flow__edge').count();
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
    const { failures, checked } = await contrastReport(page);
    expect(checked, 'text runs examined').toBeGreaterThan(100);
    expect(failures).toEqual([]);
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
        '.inv-spectral',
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

  test('the same check can fail: motion exists without the preference', async () => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    const before = await activity();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    // Guards against a check that can never see motion: with no preference the
    // page does declare transitions/animations on these elements.
    expect(before.running.length + before.motion.length).toBeGreaterThan(0);
  });
});
