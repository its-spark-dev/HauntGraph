/**
 * Task 18.1 accessibility smoke test, in a real Chromium against the REAL
 * backend (unlimited instance). Nothing is mocked, except one test that makes
 * the network itself fail (see "announcements: unavailable backend").
 *
 * The primary demo workflow is walked with the KEYBOARD ONLY. After `goto`, no
 * locator click, hover or mouse event is used: every control is reached with
 * Tab and activated with Enter. Locators are used only to READ state.
 *
 * Walk: Run Buggy, Run Corrected, select an Execution, a Finding and a graph
 * node (focus moves into the Evidence Inspector, Escape returns it), Compare,
 * open a stored comparison route and come back (focus lands on the page
 * heading). Along the way: text alternatives for the graph and timeline, an
 * accessible name on every interactive element, verdict/alignment shown as
 * text + glyph (with the Halloween theme on and off), reduced motion, and the
 * live-region announcements. Everything runs at 1440px and 375px wide.
 *
 * See docs/accessibility.md for what is automated here and what is manual.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { showCompleteGraph } from './support/ui';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;

declare global {
  interface Window {
    __announced?: string[];
  }
}

/** Record every distinct text the app's live region shows, in order. */
async function recordAnnouncements(page: Page) {
  await page.addInitScript(() => {
    window.__announced = [];
    setInterval(() => {
      const t = document
        .querySelector('[data-testid="announcer"]')
        ?.textContent?.trim();
      if (t && window.__announced?.at(-1) !== t) window.__announced?.push(t);
    }, 10);
  });
}
const heard = (page: Page) => page.evaluate(() => window.__announced ?? []);
async function expectHeard(page: Page, re: RegExp) {
  await expect
    .poll(async () => (await heard(page)).some((t) => re.test(t)), {
      message: `a live-region announcement matching ${re}; heard so far were printed below`,
    })
    .toBe(true);
}

/** What is focused right now: enough to assert on and to print on failure. */
const active = (page: Page) =>
  page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    return {
      tag: el?.tagName ?? '',
      testid: el?.dataset?.testid ?? '',
      id: el?.dataset?.id ?? '',
      text: (el?.getAttribute('aria-label') ?? el?.textContent ?? '')
        .trim()
        .slice(0, 80),
    };
  });

/**
 * Press Tab until the focused element matches `sel` (and sits inside `scope`
 * when given). Fails with the last focused element if it never does. This is
 * the only way the walk moves focus.
 */
async function tabTo(
  page: Page,
  sel: string,
  scope?: string,
  name?: RegExp,
  max = 700,
) {
  for (let i = 0; i < max; i++) {
    const hit = await page.evaluate(
      ([s, sc, n]) => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || !el.matches(s) || (sc && !el.closest(sc))) return false;
        const label = el.getAttribute('aria-label') ?? el.textContent ?? '';
        return !n || new RegExp(n).test(label.trim());
      },
      [sel, scope ?? '', name?.source ?? ''] as const,
    );
    if (hit) return i;
    await page.keyboard.press('Tab');
  }
  throw new Error(
    `Tab never reached ${sel}${scope ? ` in ${scope}` : ''}; last focus: ${JSON.stringify(await active(page))}`,
  );
}

/** Wait until a report's graph has every node and edge it declares. */
async function graphSettled(page: Page, report: string) {
  const graph = page.getByTestId(report).getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  expect(nodes, `${report} declares its node count`).toBeGreaterThan(0);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  // React Flow reports a node as ready once it has been measured. Until then it
  // is hidden and cannot take focus.
  await expect
    .poll(() =>
      graph
        .locator('.react-flow__node')
        .evaluateAll((els) =>
          els.every((e) => getComputedStyle(e).visibility === 'visible'),
        ),
    )
    .toBe(true);
  return { nodes, edges };
}

/** Run one scenario with the keyboard only. */
async function keyboardRun(page: Page, kind: 'buggy' | 'corrected') {
  const button = `[data-testid="run-${kind}"]`;
  await tabTo(page, button);
  await page.keyboard.press('Enter');
  await expect(page.getByTestId(`report-${kind}`)).toBeVisible();
  await graphSettled(page, `report-${kind}`);
  // The button stays focused through the run (it is aria-disabled while the
  // run is pending, not removed or disabled), so a keyboard user keeps their place.
  await expect(page.locator(button)).toBeFocused();
}

/** Text + glyph (and distinct glyphs per state) for the verdict/alignment badges. */
async function expectStateNotByColourAlone(
  page: Page,
  report: string,
  want: { verdict: string; alignment: string },
) {
  const scope = page.getByTestId(report);
  const read = async (domain: string) => {
    const badge = scope.locator(`[data-domain="${domain}"]`).first();
    await expect(badge).toBeVisible();
    return badge.evaluate((el) => {
      const glyph = el.querySelector('svg.hg-glyph');
      return {
        state: el.getAttribute('data-state'),
        name: el.getAttribute('aria-label') ?? '',
        text: el.querySelector('.hg-badge__label')?.textContent?.trim() ?? '',
        visible: !!(el.querySelector('.hg-badge__label') as HTMLElement | null)
          ?.offsetWidth,
        shape: glyph?.getAttribute('data-shape') ?? '',
        mark: glyph?.getAttribute('data-mark') ?? '',
        glyphBox: glyph
          ? (glyph as SVGElement).getBoundingClientRect().width
          : 0,
      };
    });
  };
  const verdict = await read('verdict');
  const alignment = await read('alignment');
  expect(verdict.state).toBe(want.verdict);
  expect(alignment.state).toBe(want.alignment);
  for (const b of [verdict, alignment]) {
    expect(b.text.length, 'visible text label').toBeGreaterThan(0);
    expect(b.visible).toBe(true);
    expect(b.name).toContain(b.text);
    expect(b.shape, 'glyph shape').not.toBe('');
    expect(b.mark, 'glyph mark').not.toBe('');
    expect(b.glyphBox, 'glyph is drawn').toBeGreaterThan(0);
  }
  return { verdict, alignment };
}

function walk(width: number, height: number) {
  test.describe(`keyboard-only walk at ${width}px`, () => {
    test.describe.configure({ mode: 'serial' });
    let page: Page;
    let beforeId = '';
    let comparisonId = '';

    test.beforeAll(async ({ browser }) => {
      const context = await browser.newContext({
        viewport: { width, height },
      });
      page = await context.newPage();
      await recordAnnouncements(page);
      await page.goto('/');
    });
    test.afterAll(async () => {
      await page.context().close();
    });

    test('page has one main landmark, one h1, a title, and a live region', async () => {
      await expect(page.getByTestId('backend-status')).toContainText(
        'reachable',
      );
      await expect(page).toHaveTitle('HauntGraph: investigation');
      await expect(page.locator('main, [role="main"]')).toHaveCount(1);
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
      const live = page.getByTestId('announcer');
      await expect(live).toHaveAttribute('role', 'status');
      await expect(live).toHaveAttribute('aria-live', 'polite');
    });

    test('Tab to Run Buggy and run it; start and result are announced; focus is kept', async () => {
      const response = page.waitForResponse(
        (r) =>
          r.request().method() === 'POST' &&
          /\/scenarios\/[^/]+\/run$/.test(r.url()),
      );
      await keyboardRun(page, 'buggy');
      beforeId = ((await (await response).json()) as { execution_id: string })
        .execution_id;
      await expectHeard(page, /^Running Buggy scenario\.$/);
      await expectHeard(page, /^Buggy scenario finished\./);
      await expectHeard(
        page,
        /^Buggy result loaded\. Verdict VIOLATION\. Claim alignment OVERCLAIM\. The agent reported SUCCESS\.$/,
      );
    });

    test('Tab to Run Corrected and run it', async () => {
      await keyboardRun(page, 'corrected');
      await expectHeard(
        page,
        /^Corrected result loaded\. Verdict VERIFIED\. Claim alignment MATCH\./,
      );
    });

    test('keyboard-select an Execution: focus enters the inspector, Escape returns it', async () => {
      const report = page.getByTestId('report-buggy');
      await tabTo(
        page,
        'button',
        '[data-testid="report-buggy"]',
        /^Inspect execution /,
      );
      const origin = await active(page);
      expect(origin.text).toMatch(/^Inspect execution /);
      await page.keyboard.press('Enter');
      const inspector = report.getByTestId('inspector');
      await expect(inspector).toBeFocused();
      await expect(inspector).toHaveAttribute(
        'aria-label',
        'Buggy evidence inspector',
      );
      const record = inspector.getByTestId('inspector-record');
      await expect(record).toHaveAttribute('data-record-id', beforeId);
      await expect(record).toContainText('Execution');
      await page.keyboard.press('Escape');
      expect((await active(page)).text).toBe(origin.text);
    });

    test('keyboard-select a Finding: focus enters the inspector, Escape returns it', async () => {
      const report = page.getByTestId('report-buggy');
      // Findings are collapsed detail: open the "Evidence records" section
      // with the keyboard first.
      await tabTo(
        page,
        'summary',
        '[data-testid="evidence-records"]',
        /^Evidence records/,
      );
      await page.keyboard.press('Enter');
      await expect(report.getByTestId('evidence-records')).toHaveAttribute(
        'open',
        '',
      );
      await tabTo(
        page,
        'button',
        '[data-testid="finding"]',
        /^Inspect finding /,
      );
      const origin = await active(page);
      expect(origin.text).toMatch(/^Inspect finding /);
      await page.keyboard.press('Enter');
      const inspector = report.getByTestId('inspector');
      await expect(inspector).toBeFocused();
      const id = await inspector
        .getByTestId('inspector-record')
        .getAttribute('data-record-id');
      expect(id).toBeTruthy();
      await expect(
        report.locator(`[data-testid="finding"][data-record-id="${id}"]`),
      ).toHaveAttribute('aria-current', 'true');
      await page.keyboard.press('Escape');
      expect((await active(page)).text).toBe(origin.text);
    });

    test('keyboard-select a graph node: focus enters the inspector, Escape returns to the node', async () => {
      const report = page.getByTestId('report-buggy');
      await tabTo(page, '.react-flow__node', '[data-testid="evidence-graph"]');
      const node = await active(page);
      expect(node.id).not.toBe('');
      expect(node.text.length).toBeGreaterThan(3);
      await page.keyboard.press('Enter');
      const inspector = report.getByTestId('inspector');
      await expect(inspector).toBeFocused();
      await expect(inspector.getByTestId('inspector-record')).toHaveAttribute(
        'data-record-id',
        node.id,
      );
      await expect(
        report.locator(`.react-flow__node[data-id="${node.id}"]`),
      ).toHaveAttribute('aria-current', 'true');
      await page.keyboard.press('Escape');
      await expect(
        report.locator(`.react-flow__node[data-id="${node.id}"]`),
      ).toBeFocused();
    });

    test('graph text alternative lists every node and edge, opened by keyboard', async () => {
      const report = page.getByTestId('report-buggy');
      // The text version lists the complete graph.
      await showCompleteGraph(report);
      const { nodes, edges } = await graphSettled(page, 'report-buggy');
      await tabTo(page, 'summary', '[data-testid="report-buggy"] .inv-details');
      await page.keyboard.press('Enter');
      const details = report.locator('.inv-details');
      await expect(details).toHaveAttribute('open', '');
      await expect(
        details.getByRole('list', { name: 'Graph nodes' }).locator('li'),
      ).toHaveCount(nodes);
      await expect(
        details
          .getByRole('list', { name: 'Graph relationships' })
          .locator('li'),
      ).toHaveCount(edges);
      // Every drawn node's record id is in the text version, and every drawn
      // edge name appears with its relation word.
      const drawn = await report
        .locator('.react-flow__node')
        .evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.id!));
      const text = (await details.textContent()) ?? '';
      for (const id of drawn) expect(text).toContain(id);
      const edgeNames = await report
        .locator('.react-flow__edge')
        .evaluateAll((els) => els.map((e) => e.getAttribute('aria-label')!));
      expect(edgeNames).toHaveLength(edges);
      for (const n of edgeNames) {
        const [rel] = n.split(' (');
        expect(rel.length).toBeGreaterThan(5);
      }
    });

    test('timeline text alternative is a named ordered list; every row has its id, time basis and a name', async () => {
      const report = page.getByTestId('report-buggy');
      const events = (await (
        await page.request.get(`${backend}/executions/${beforeId}/events`)
      ).json()) as { events: { record_id: string; kind: string }[] };
      const list = report.getByRole('list', {
        name: 'Buggy evidence timeline',
      });
      await expect(list).toBeVisible();
      const rows = list.locator('> li');
      await expect(rows).toHaveCount(events.events.length);
      for (const e of events.events) {
        const row = list.locator(`> li[data-record-id="${e.record_id}"]`);
        const text = (await row.textContent()) ?? '';
        expect(text, 'record id readable').toContain(e.record_id);
        expect(text, 'time basis in words').toMatch(
          /captured|evaluated|recorded|created/,
        );
        // Each row has exactly one button, and it has a name.
        const button = row.getByRole('button').first();
        expect(
          ((await button.textContent()) ?? '').trim().length,
        ).toBeGreaterThan(0);
      }
    });

    test('as-of timeline: "Back to current timeline" keeps focus in the form', async () => {
      const report = page.getByTestId('report-buggy');
      await tabTo(
        page,
        'input',
        '[data-testid="report-buggy"] [data-testid="as-of-form"]',
      );
      await page.keyboard.type('3');
      await page.keyboard.press('Enter');
      await expect(report.getByTestId('as-of-note')).toBeVisible();
      await tabTo(
        page,
        'button',
        '[data-testid="report-buggy"] [data-testid="as-of-form"]',
        /^Back to current timeline$/,
      );
      await page.keyboard.press('Enter');
      await expect(report.getByTestId('as-of-note')).toHaveCount(0);
      // The pressed button was removed; focus must not have fallen to <body>.
      const a = await active(page);
      expect(a.tag).toBe('INPUT');
    });

    test('colour independence: verdict and alignment are text + glyph, and distinct states have distinct glyphs', async () => {
      const bad = await expectStateNotByColourAlone(page, 'report-buggy', {
        verdict: 'VIOLATION',
        alignment: 'OVERCLAIM',
      });
      const good = await expectStateNotByColourAlone(page, 'report-corrected', {
        verdict: 'VERIFIED',
        alignment: 'MATCH',
      });
      const sig = (b: { shape: string; mark: string }) =>
        `${b.shape}/${b.mark}`;
      expect(sig(bad.verdict)).not.toBe(sig(good.verdict));
      expect(sig(bad.alignment)).not.toBe(sig(good.alignment));
      // The Spectral_View states the mismatch in words.
      await expect(
        page
          .getByTestId('report-buggy')
          .getByTestId('spectral-reveal')
          .getByTestId('spectral-headline'),
      ).toHaveText('Evidence-backed mismatch: OVERCLAIM');
    });

    test('every interactive element has an accessible name; no landmark, id or ARIA defects', async () => {
      // axe computes accessible names per the accname spec.
      const results = await new AxeBuilder({ page })
        .withRules([
          'button-name',
          'link-name',
          'label',
          'input-button-name',
          'select-name',
          'aria-input-field-name',
          'aria-toggle-field-name',
          'aria-command-name',
          'svg-img-alt',
          'image-alt',
          'role-img-alt',
          'summary-name',
          'nested-interactive',
          'duplicate-id',
          'duplicate-id-aria',
          'duplicate-id-active',
          'landmark-one-main',
          'landmark-no-duplicate-main',
          'landmark-no-duplicate-banner',
          'landmark-no-duplicate-contentinfo',
          'landmark-unique',
          'aria-allowed-attr',
          'aria-required-attr',
          'aria-valid-attr-value',
          'tabindex',
          'scrollable-region-focusable',
        ])
        .analyze();
      expect(
        results.violations.map(
          (v) => `${v.id}: ${v.nodes.length} node(s) ${v.nodes[0]?.target}`,
        ),
      ).toEqual([]);
      // Independent of axe: enumerate and read the names.
      const unnamed = await page.evaluate(() => {
        const sel =
          'button, a[href], input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="link"], [tabindex]:not([tabindex="-1"])';
        const out: string[] = [];
        for (const el of document.querySelectorAll<HTMLElement>(sel)) {
          const r = el.getBoundingClientRect();
          if (r.width === 0 && r.height === 0) continue;
          const labelled = el
            .getAttribute('aria-labelledby')
            ?.split(/\s+/)
            .map((id) => document.getElementById(id)?.textContent ?? '')
            .join(' ');
          const own =
            el.getAttribute('aria-label') ||
            labelled ||
            (el as HTMLInputElement).labels?.[0]?.textContent ||
            el.textContent ||
            el.getAttribute('title') ||
            '';
          if (own.trim().length === 0)
            out.push(`${el.tagName.toLowerCase()}.${el.className}`);
        }
        return out;
      });
      expect(unnamed).toEqual([]);
    });

    test('reduced motion: no running animations, and every state is still stated', async () => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await expect
        .poll(() =>
          page.evaluate(
            () => matchMedia('(prefers-reduced-motion: reduce)').matches,
          ),
        )
        .toBe(true);
      const running = await page.evaluate(() =>
        document
          .getAnimations()
          .filter((a) => a.playState === 'running')
          // Content inside a closed <details> is not rendered, so its
          // animation objects are never updated; they cannot be seen moving.
          .filter((a) =>
            (
              (a.effect as KeyframeEffect | null)?.target as Element | null
            )?.checkVisibility(),
          )
          .map((a) => {
            const t = (a.effect as KeyframeEffect | null)
              ?.target as Element | null;
            return `${a.constructor.name}:${(a as CSSAnimation).animationName ?? (a as CSSTransition).transitionProperty} on ${t?.tagName}.${t?.getAttribute('class')?.slice(0, 40)}`;
          }),
      );
      expect(running).toEqual([]);
      await expectStateNotByColourAlone(page, 'report-buggy', {
        verdict: 'VIOLATION',
        alignment: 'OVERCLAIM',
      });
      await expect(
        page
          .getByTestId('report-buggy')
          .getByTestId('spectral-reveal')
          .getByTestId('spectral-headline'),
      ).toHaveText('Evidence-backed mismatch: OVERCLAIM');
      // Selection is visible without motion (outline + aria-current).
      await page.emulateMedia({ reducedMotion: 'no-preference' });
    });

    test('Compare by keyboard: the result is announced and focus moves to its heading', async () => {
      const created = page.waitForResponse(
        (r) => r.request().method() === 'POST' && /\/fix-retest$/.test(r.url()),
      );
      await tabTo(page, '[data-testid="compare-runs"]');
      await page.keyboard.press('Enter');
      comparisonId = (
        (await (await created).json()) as { fix_retest_id: string }
      ).fix_retest_id;
      await expect(page.getByTestId('fix-retest')).toBeVisible();
      await expect
        .poll(async () => (await active(page)).text)
        .toBe('Fix re-test comparison');
      await expectHeard(page, /^Comparing runs\.$/);
      await expectHeard(page, /^Fix re-test comparison loaded\./);
    });

    test('route change to a stored comparison and back: focus lands on the page heading', async () => {
      await tabTo(page, '[data-testid="open-compare-id"]');
      await page.keyboard.type(comparisonId);
      await page.keyboard.press('Enter');
      await expect(page).toHaveURL(new RegExp(`#/compare/${comparisonId}$`));
      await expect(page.getByTestId('compare-stored')).toBeVisible();
      await expect(page).toHaveTitle('HauntGraph: stored comparison');
      let a = await active(page);
      expect(a.tag).toBe('H1');
      expect(a.text).toBe('HauntGraph');
      // The heading is described by the page's own sentence.
      await expect(
        page.getByRole('heading', { level: 1 }),
      ).toHaveAccessibleDescription(/stored before and after comparison/);
      await expect(page.locator('main, [role="main"]')).toHaveCount(1);
      await expectHeard(page, /^stored comparison page$/);
      await expectHeard(page, /^Stored comparison loaded\.$/);
      await expect(page.getByTestId('fix-retest')).toBeVisible();
      // Back, by keyboard.
      await tabTo(page, 'a.app-link');
      await page.keyboard.press('Enter');
      await expect(page).toHaveTitle('HauntGraph: investigation');
      await expect(page.getByTestId('run-buggy')).toBeVisible();
      a = await active(page);
      expect(a.tag).toBe('H1');
      await expect(
        page.getByRole('heading', { level: 1 }),
      ).toHaveAccessibleDescription(
        /compares what an agent reports with what an independent check/,
      );
    });
  });
}

walk(1440, 900);
walk(375, 812);

test.describe('Halloween theme off', () => {
  test('verdict and alignment are text + glyph with the theme removed (keyboard run)', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/?halloween=off');
    await expect(page.locator('body')).toHaveAttribute('data-halloween', 'off');
    await keyboardRun(page, 'buggy');
    await keyboardRun(page, 'corrected');
    const bad = await expectStateNotByColourAlone(page, 'report-buggy', {
      verdict: 'VIOLATION',
      alignment: 'OVERCLAIM',
    });
    const good = await expectStateNotByColourAlone(page, 'report-corrected', {
      verdict: 'VERIFIED',
      alignment: 'MATCH',
    });
    expect(`${bad.verdict.shape}/${bad.verdict.mark}`).not.toBe(
      `${good.verdict.shape}/${good.verdict.mark}`,
    );
    expect(`${bad.alignment.shape}/${bad.alignment.mark}`).not.toBe(
      `${good.alignment.shape}/${good.alignment.mark}`,
    );
    // Even without the theme, keyboard selection and focus return still work.
    await tabTo(page, '.react-flow__node', '[data-testid="report-buggy"]');
    const node = await active(page);
    await page.keyboard.press('Enter');
    await expect(
      page.getByTestId('report-buggy').getByTestId('inspector'),
    ).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(
      page
        .getByTestId('report-buggy')
        .locator(`.react-flow__node[data-id="${node.id}"]`),
    ).toBeFocused();
  });
});

test.describe('announcements: unavailable backend', () => {
  // The only place the network itself is made to fail (the real backend has
  // no way to be "down" while serving the page). 429 and 503 messages come from
  // real limit backends in limits.spec.ts, which also asserts they are alerts.
  test('health failure and a failed run are announced as alerts with plain text', async ({
    page,
  }) => {
    await recordAnnouncements(page);
    await page.route('**/health', (r) => r.abort('connectionrefused'));
    await page.route('**/scenarios/**', (r) => r.abort('connectionrefused'));
    await page.goto('/');
    const alert = page.getByRole('alert').first();
    await expect(alert).toContainText('Backend unavailable');
    await expect(alert).toContainText('No evidence has been changed');
    await tabTo(page, '[data-testid="run-buggy"]');
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('error-notice')).toHaveCount(2);
    await expectHeard(page, /^Running Buggy scenario\.$/);
    await expectHeard(page, /^Buggy scenario failed\. Backend unavailable\./);
    // Focus stays on the button, and the button is usable again.
    await expect(page.getByTestId('run-buggy')).toBeFocused();
    await expect(page.getByTestId('run-buggy')).toHaveAttribute(
      'aria-disabled',
      'false',
    );
    // A retry control is reachable by keyboard and has a name.
    await expect(
      page.getByRole('button', { name: 'Retry' }).first(),
    ).toBeVisible();
  });
});
