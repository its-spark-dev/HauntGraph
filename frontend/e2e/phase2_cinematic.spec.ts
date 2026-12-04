/**
 * Phase 2 (P1) and Phase 3 (P2): before/after resolution, consolidation that
 * keeps every record reachable, decorative layers (scanlines, motes), and
 * evidence-path illumination from the API's own edges. Real backend; nothing
 * is mocked (a route only DELAYS real responses to prove ordering).
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { lazyJson } from './support/lazyJson';
import { showCompleteGraph } from './support/ui';
const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;
const arcFrontend = process.env.E2E_ARC_FRONTEND ?? '';
const seed = lazyJson<{ fix_retest_id: string }>('E2E_SEED_FILE');
const arc = lazyJson<{
  repair: { fix_retest_id: string };
  control: { fix_retest_id: string };
}>('E2E_ARC_FILE');
interface ApiEvidence {
  claims: { id: string }[];
  tool_invocations: { id: string; attempt_number: number; outcome: string }[];
  observations: { id: string }[];
  findings: { id: string }[];
}
interface ApiGraph {
  nodes: { id: string }[];
  edges: { id: string; source: string; target: string }[];
}
interface ApiVerdict {
  current_verdict: { id: string; verdict: string };
  current_alignment: { id: string; alignment: string };
  evaluation_history: { id: string }[];
}
interface ApiCompare {
  before_execution_id: string;
  after_execution_id: string;
  fix_case: string;
  fix_evidence_status: string;
}
const get = async <T>(page: Page, base: string, path: string): Promise<T> => {
  const r = await page.request.get(`${base}${path}`);
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
};
const settled = async (report: Locator) => {
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
};
async function runKind(page: Page, kind: 'buggy' | 'corrected') {
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === 'POST' &&
      /\/scenarios\/[^/]+\/run$/.test(r.url()),
  );
  await page.getByTestId(`run-${kind}`).click();
  return ((await (await response).json()) as { execution_id: string })
    .execution_id;
}
test.describe.configure({ mode: 'serial' });
test('P1: resolution appears only after the data, and matches it', async ({
  page,
}) => {
  let delayed = 0;
  await page.route('**/executions/*/evidence', async (route) => {
    delayed++;
    await new Promise((r) => setTimeout(r, 900));
    await route.continue();
  });
  await page.goto(`/#/compare/${seed.fix_retest_id}`);
  await expect(page.getByTestId('compare-stored')).toBeVisible();
  // Data not yet present: no before/after block, so nothing can be resolving.
  await page.waitForTimeout(300);
  await expect(page.getByTestId('before-after-summary')).toHaveCount(0);
  const summary = page.getByTestId('before-after-summary');
  await expect(summary).toBeVisible();
  expect(delayed).toBeGreaterThan(0);
  const cmp = await get<ApiCompare>(
    page,
    backend,
    `/fix-retest/${seed.fix_retest_id}`,
  );
  const before = await get<ApiEvidence>(
    page,
    backend,
    `/executions/${cmp.before_execution_id}/evidence`,
  );
  const after = await get<ApiEvidence>(
    page,
    backend,
    `/executions/${cmp.after_execution_id}/evidence`,
  );
  const bv = await get<ApiVerdict>(
    page,
    backend,
    `/executions/${cmp.before_execution_id}/verdict`,
  );
  const av = await get<ApiVerdict>(
    page,
    backend,
    `/executions/${cmp.after_execution_id}/verdict`,
  );
  const resolved =
    bv.current_verdict.verdict === 'VIOLATION' &&
    bv.current_alignment.alignment === 'OVERCLAIM' &&
    av.current_verdict.verdict === 'VERIFIED' &&
    av.current_alignment.alignment === 'MATCH';
  await expect(summary).toHaveAttribute(
    'data-resolution',
    resolved ? 'exposed-verified' : 'none',
  );
  const chips = async (side: 'before' | 'after') =>
    summary
      .locator(`.ba__side[data-phase="${side}"] .ba__attempt[data-attempt]`)
      .evaluateAll((els) =>
        els.map((e) => [
          e.getAttribute('data-attempt'),
          e.getAttribute('data-outcome'),
        ]),
      );
  const expected = (e: ApiEvidence) =>
    [...e.tool_invocations]
      .sort((a, b) => a.attempt_number - b.attempt_number)
      .map((t) => [String(t.attempt_number), t.outcome]);
  expect(await chips('before')).toEqual(expected(before));
  expect(await chips('after')).toEqual(expected(after));
  // Equivalence and provenance are one action away.
  await summary.getByText('Equivalence and fix provenance').click();
  const prov = summary.getByTestId('ba-provenance');
  await expect(prov).toContainText(cmp.fix_case);
  await expect(prov).toContainText(cmp.fix_evidence_status);
  await expect(prov).toContainText('git_confirmed');
  await expect(prov).toContainText('Manifest equivalence');
});
test('P1: the existing-implementations comparison never looks verified', async ({
  page,
}) => {
  await page.goto(`${arcFrontend}/#/compare/${arc.control.fix_retest_id}`);
  const summary = page.getByTestId('before-after-summary');
  await expect(summary).toBeVisible();
  await expect(page.getByTestId('summary-fix-label')).not.toContainText(
    'verified_git',
  );
  await expect(page.getByTestId('summary-fix-label')).toContainText(
    'unverified',
  );
  await summary.getByText('Equivalence and fix provenance').click();
  await expect(summary.getByTestId('ba-provenance')).not.toContainText(
    'verified_development_fix',
  );
  expect(await page.getByTestId('repair-showcase').count()).toBe(0);
});
test('P1: consolidated view keeps every API record reachable', async ({
  page,
}) => {
  await page.goto('/');
  const id = await runKind(page, 'buggy');
  const report = page.getByTestId('report-buggy');
  await settled(report);
  const ev = await get<ApiEvidence>(
    page,
    backend,
    `/executions/${id}/evidence`,
  );
  const vd = await get<ApiVerdict>(page, backend, `/executions/${id}/verdict`);
  const all = [
    ...ev.claims,
    ...ev.tool_invocations,
    ...ev.observations,
    ...ev.findings,
    vd.current_verdict,
    vd.current_alignment,
  ].map((r) => r.id);
  expect(all.length).toBeGreaterThan(5);
  // Open every disclosure: nothing may be removed, only folded.
  await report
    .locator('details')
    .evaluateAll((els) =>
      els.forEach((e) => ((e as HTMLDetailsElement).open = true)),
    );
  for (const rid of all) {
    const reach = report.locator(
      `[data-record-id="${rid}"], [data-trail-record-id="${rid}"], button:has-text("${rid.slice(-6)}")`,
    );
    expect(await reach.count(), rid).toBeGreaterThan(0);
  }
  // The compact fixture label is present, and the full notice is one action away.
  const notice = report.locator('aside.hg-notice[data-kind]').first();
  await expect(notice).toBeVisible();
  await expect(notice).toContainText('Laboratory fixture.');
  await notice.getByText('Full notice').click();
  await expect(notice.getByTestId('notice-full')).toContainText(
    'not a real-world observation',
  );
});
test('P2: decorative layers are aria-hidden, bounded, and motion-free when reduced', async ({
  browser,
}) => {
  const ctx = await browser.newContext({ reducedMotion: 'no-preference' });
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    const w = window as unknown as { __raf: number };
    w.__raf = 0;
    const orig = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = (cb) => {
      w.__raf++;
      return orig(cb);
    };
  });
  await page.goto('/');
  await runKind(page, 'buggy');
  const report = page.getByTestId('report-buggy');
  await settled(report);
  await page.waitForTimeout(1500);
  const motes = page.locator('.hg-atmosphere .hg-mote');
  expect(await motes.count()).toBeGreaterThan(0);
  expect(await motes.count()).toBeLessThanOrEqual(12);
  expect(await page.locator('.hg-atmosphere').getAttribute('aria-hidden')).toBe(
    'true',
  );
  const scan = report.locator('.spx__scan');
  await expect(scan).toHaveAttribute('aria-hidden', 'true');
  const css = await scan.evaluate((e) => {
    const s = getComputedStyle(e);
    return { pe: s.pointerEvents, z: s.zIndex, anim: s.animationName };
  });
  expect(css).toEqual({ pe: 'none', z: '-1', anim: 'none' });
  // Only compositor-friendly motes animate at idle; no rAF loop is running.
  const idle = await page.evaluate(async () => {
    const w = window as unknown as { __raf: number };
    const start = w.__raf;
    await new Promise((r) => setTimeout(r, 1200));
    const running = document
      .getAnimations()
      .filter((a) => a.playState === 'running');
    return {
      rafCalls: w.__raf - start,
      running: running.length,
      nonMote: running.filter(
        (a) =>
          !(a.effect?.target as HTMLElement)?.classList.contains('hg-mote'),
      ).length,
      names: [
        ...new Set(
          running.map((a) => (a as CSSAnimation).animationName ?? '?'),
        ),
      ],
    };
  });
  console.log('idle indicators (normal motion):', JSON.stringify(idle));
  expect(idle.rafCalls).toBe(0);
  // Pre-existing state-bound effects (design.css section 3) keep running; the
  // only new continuous animation is the mote drift, at most 12 elements.
  expect(idle.running - idle.nonMote).toBeLessThanOrEqual(12);
  const known = [
    'hg-mote-drift',
    'hg-ghost-float',
    'hg-shimmer',
    'hg-breathe',
    'hg-glow',
    'hg-pulse',
    'hg-flicker',
    'hg-drift',
  ];
  for (const n of idle.names) expect(known, n).toContain(n);
  await ctx.close();
  // Reduced motion: no animation is running at all, motes are gone.
  const rctx = await browser.newContext({ reducedMotion: 'reduce' });
  const rp = await rctx.newPage();
  await rp.goto('/');
  await runKind(rp, 'buggy');
  await settled(rp.getByTestId('report-buggy'));
  await rp.waitForTimeout(800);
  expect(
    await rp.evaluate(
      () =>
        document.getAnimations().filter((a) => a.playState === 'running')
          .length,
    ),
  ).toBe(0);
  expect(
    await rp
      .locator('.hg-mote')
      .evaluateAll((els) =>
        els.every((e) => getComputedStyle(e).display === 'none'),
      ),
  ).toBe(true);
  await rctx.close();
});
test('P2: theme off strips motes, scanlines and path illumination', async ({
  page,
}) => {
  await page.goto('/?halloween=off');
  await runKind(page, 'buggy');
  const report = page.getByTestId('report-buggy');
  await settled(report);
  await expect(page.locator('.hg-mote')).toHaveCount(0);
  expect(
    await report
      .locator('.spx__scan')
      .evaluate((e) => getComputedStyle(e).display),
  ).toBe('none');
  const edge = await report
    .locator('.react-flow__edge.hg-path-edge .react-flow__edge-path')
    .first()
    .evaluate((e) => {
      const s = getComputedStyle(e);
      return { anim: s.animationName, width: s.strokeWidth };
    });
  expect(edge.anim).toBe('none');
  expect(edge.width).toBeTruthy();
  await expect(report.getByTestId('current-verdict')).toHaveText('VIOLATION');
});
test('P2: path illumination uses only edges the API returned', async ({
  page,
}) => {
  await page.goto('/');
  const id = await runKind(page, 'buggy');
  const report = page.getByTestId('report-buggy');
  await settled(report);
  const graph = await get<ApiGraph>(page, backend, `/executions/${id}/graph`);
  const apiEdges = new Map(graph.edges.map((e) => [e.id, e]));
  const lit = async () =>
    report
      .locator('.react-flow__edge.hg-path-edge')
      .evaluateAll((els) => els.map((e) => e.getAttribute('data-id') ?? ''));
  // Key path view: every drawn edge is lit, and every lit edge is an API edge
  // between two API nodes that are drawn.
  const drawn = await report
    .locator('.react-flow__edge')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-id') ?? ''));
  const nodes = await report
    .locator('.react-flow__node')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-id') ?? ''));
  const litKey = await lit();
  expect(litKey.length).toBeGreaterThan(0);
  expect(litKey.sort()).toEqual([...drawn].sort());
  for (const eid of litKey) {
    const e = apiEdges.get(eid);
    expect(e, `lit edge ${eid} is in /graph`).toBeTruthy();
    expect(nodes).toContain(e!.source);
    expect(nodes).toContain(e!.target);
  }
  // Complete graph: lit edges are a subset of the API edges; no edge is added.
  await showCompleteGraph(report);
  await expect(
    report.getByTestId('evidence-graph').locator('.react-flow__edge'),
  ).toHaveCount(graph.edges.length);
  const litFull = await lit();
  expect(litFull.length).toBeGreaterThan(0);
  for (const eid of litFull) expect(apiEdges.has(eid), eid).toBe(true);
  expect(new Set(litKey)).toEqual(new Set(litFull));
  // The text alternative names the same edges.
  await report
    .locator('details.inv-details')
    .first()
    .evaluate((e) => {
      (e as HTMLDetailsElement).open = true;
    });
  expect(await report.locator('li[data-path-edge]').count()).toBe(
    litFull.length,
  );
});
test('P2: accessibility and a rough pan/zoom indicator', async ({ page }) => {
  await page.goto('/');
  await runKind(page, 'buggy');
  await runKind(page, 'corrected');
  const report = page.getByTestId('report-buggy');
  await settled(report);
  await settled(page.getByTestId('report-corrected'));
  const r = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  expect(
    r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join()}`),
  ).toEqual([]);
  const graph = report.getByTestId('evidence-graph');
  await graph.scrollIntoViewIfNeeded();
  const box = (await graph.boundingBox())!;
  const t0 = Date.now();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  for (let i = 0; i < 12; i++) {
    await page.mouse.wheel(0, i % 2 ? 120 : -120);
    await page.waitForTimeout(16);
  }
  const wall = Date.now() - t0;
  const frames = await page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        const t = performance.now();
        let n = 0;
        const tick = () => {
          n++;
          if (performance.now() - t < 500) requestAnimationFrame(tick);
          else resolve(n * 2);
        };
        requestAnimationFrame(tick);
      }),
  );
  console.log(
    `zoom indicator: 12 wheel events in ${wall} ms wall; idle rAF fps ~${frames}`,
  );
  expect(frames).toBeGreaterThan(20);
});
