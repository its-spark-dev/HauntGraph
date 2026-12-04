/**
 * Phase 1 (P0): cinematic investigation landing, evidence-driven progress,
 * Reveal Reality, Evidence Trail and the recorded repair showcase. Real
 * backend, nothing mocked.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { lazyJson } from './support/lazyJson';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;
const arcFrontend = process.env.E2E_ARC_FRONTEND ?? '';
const seed = lazyJson<{ fix_retest_id: string }>('E2E_SEED_FILE');
const arc = lazyJson<{
  repair: { fix_retest_id: string };
  control: { fix_retest_id: string };
}>('E2E_ARC_FILE');

interface ApiEvidence {
  claims: { id: string }[];
  tool_invocations: { id: string; outcome: string }[];
  observations: { id: string; observation_type: string }[];
}
interface ApiVerdict {
  current_verdict: { id: string; verdict: string };
  current_alignment: { id: string; alignment: string };
}

test.describe.configure({ mode: 'serial' });
let page: Page;
const posts: string[] = [];
let buggyId = '';
const getJson = async <T>(path: string): Promise<T> => {
  const r = await page.request.get(`${backend}${path}`);
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
};
const stageStates = async () =>
  page
    .getByTestId('investigation-progress')
    .locator('[data-testid^="stage-"][data-state]')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-state')));
const noSerious = async (scope?: string) => {
  let b = new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']);
  if (scope) b = b.include(scope);
  const r = await b.analyze();
  expect(
    r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join()}`),
  ).toEqual([]);
};

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  page.on('request', (req) => {
    if (req.method() === 'POST') posts.push(new URL(req.url()).pathname);
  });
});
test.afterAll(async () => {
  await page.context().close();
});

test('first visit: dramatic landing, no completed stages, no spoilers', async () => {
  await page.goto('/');
  await expect(
    page.getByRole('heading', { level: 1, name: 'HauntGraph' }),
  ).toBeVisible();
  await expect(page.getByText('YOUR AI SAID SUCCESS.')).toBeVisible();
  await expect(page.getByText('But did it really?')).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Investigate the Claim' }),
  ).toBeVisible();
  await expect(page.getByTestId('run-corrected')).toBeVisible();
  await expect(page.getByTestId('landing')).toContainText(
    'independently investigates whether AI agents actually achieved',
  );
  await expect(
    page.locator('aside.hg-notice[data-kind]').first(),
  ).toBeVisible();
  expect(await stageStates()).toEqual([
    'current',
    'pending',
    'pending',
    'pending',
    'pending',
  ]);
  for (const id of ['result-summary', 'evidence-trail', 'repair-showcase']) {
    await expect(page.getByTestId(id)).toHaveCount(0);
  }
  await noSerious();
});

test('the CTA runs the real buggy scenario with exactly one POST; stages follow the API', async () => {
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === 'POST' &&
      /\/scenarios\/[^/]+\/run$/.test(r.url()),
  );
  await page.getByTestId('run-buggy').click();
  buggyId = ((await (await response).json()) as { execution_id: string })
    .execution_id;
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await expect(page.getByTestId('landing')).toHaveCount(0);
  expect(posts.filter((p) => p.includes('/scenarios/'))).toHaveLength(1);
  const v = await getJson<ApiVerdict>(`/executions/${buggyId}/verdict`);
  expect(v.current_alignment.alignment).toBe('OVERCLAIM');
  await expect
    .poll(stageStates)
    .toEqual(['done', 'done', 'current', 'pending', 'pending']);
  await expect(page.getByTestId('progress-source')).toHaveText(
    'Data from this session',
  );
});

test('trail steps are built from the API records and open the inspector; Escape returns focus', async () => {
  const ev = await getJson<ApiEvidence>(`/executions/${buggyId}/evidence`);
  const v = await getJson<ApiVerdict>(`/executions/${buggyId}/verdict`);
  const trail = page.getByTestId('report-buggy').getByTestId('evidence-trail');
  await expect(trail).toContainText('not a proof of causation');
  await expect(trail.getByTestId('trail-step-claim')).toContainText(
    'Agent reported SUCCESS',
  );
  const rolled = ev.tool_invocations.find((t) => t.outcome === 'rolled_back')!;
  await expect(trail.getByTestId('trail-step-tool')).toContainText(
    'rolled back',
  );
  await expect(
    trail
      .getByTestId('trail-step-observation')
      .locator('[data-trail-record-id]'),
  ).toHaveCount(ev.observations.length);
  await expect(trail.getByTestId('trail-step-verdict')).toContainText(
    'VIOLATION / OVERCLAIM',
  );
  const open = trail.locator(`[data-trail-record-id="${rolled.id}"]`);
  // P1.2: each step's record buttons sit one click away, under the step's
  // "Open N records" control.
  await trail.getByTestId('trail-step-tool').locator('summary').click();
  await expect(open).toBeVisible();
  await open.focus();
  await page.keyboard.press('Enter');
  const inspector = page.getByTestId('report-buggy').getByTestId('inspector');
  await expect(inspector).toBeFocused();
  await expect(inspector).toContainText(rolled.id);
  await page.keyboard.press('Escape');
  await expect(open).toBeFocused();
  for (const id of [v.current_verdict.id, v.current_alignment.id]) {
    await expect(trail.locator(`[data-trail-record-id="${id}"]`)).toHaveCount(
      1,
    );
  }
});

test('Reveal Reality works by keyboard, plays in order, and keeps the claim vs result visible', async () => {
  const spectral = page
    .getByTestId('report-buggy')
    .getByTestId('spectral-reveal');
  const rr = spectral.getByTestId('reveal-reality');
  await expect(rr.getByTestId('reveal-summary')).toContainText(
    'Claimed SUCCESS. Independent verdict VIOLATION. Alignment OVERCLAIM.',
  );
  await expect(rr.getByTestId('reveal-steps')).toHaveCount(0);
  await rr.getByTestId('reveal-reality-button').focus();
  await page.keyboard.press('Enter');
  await expect(rr).toHaveAttribute('data-complete', 'true', { timeout: 6000 });
  await expect(rr).toHaveAttribute('data-emphasis', 'interference');
  await expect(rr.getByTestId('reveal-steps').locator('> li')).toHaveCount(5);
  // existing hooks keep working
  await expect(spectral.getByTestId('spectral-headline')).toContainText(
    'OVERCLAIM',
  );
  // stage 3 is now done because the reader acted
  expect(await stageStates()).toEqual([
    'done',
    'done',
    'done',
    'current',
    'pending',
  ]);
  const before = await rr.boundingBox();
  await page.waitForTimeout(400);
  expect(await rr.boundingBox()).toEqual(before);
  await noSerious();
});

test('corrected run and Compare: unverified comparison stage is not called a repair', async () => {
  await page.getByTestId('run-corrected').click();
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await page.getByTestId('compare-runs').click();
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  await expect(page.getByTestId('stage-repair_examined')).toContainText(
    'unverified source change',
  );
  await expect(page.getByTestId('stage-repair_examined')).toHaveAttribute(
    'data-state',
    'done',
  );
  await expect(page.getByTestId('stage-outcome_verified')).toHaveAttribute(
    'data-state',
    'done',
  );
  await expect(page.getByTestId('repair-showcase')).toHaveCount(0);
  const ct = page
    .getByTestId('report-corrected')
    .getByTestId('trail-step-tool');
  await expect(ct).toContainText(
    'attempt 1 rolled back, then attempt 2 committed',
  );
  await noSerious();
});

test('Skip to expert views moves focus without changing the route', async () => {
  const hash = await page.evaluate(() => location.hash);
  await page.getByTestId('skip-to-expert').first().click();
  await expect(page.locator('#expert-views')).toBeFocused();
  expect(await page.evaluate(() => location.hash)).toBe(hash);
});

test('stored verified_git comparison shows the showcase, labelled RECORDED', async () => {
  await page.goto(`/#/compare/${seed.fix_retest_id}`);
  const show = page.getByTestId('repair-showcase');
  await expect(show).toBeVisible();
  await expect(show).toContainText('RECORDED');
  // Not the documented Wave 17 case: no Kiro activity is claimed.
  await expect(show).toHaveAttribute('data-documented-case', 'false');
  await expect(show.getByTestId('showcase-distinction')).toContainText(
    'not proof the behaviour is correct',
  );
  await expect(show.getByTestId('showcase-equivalence')).toHaveText(
    'equivalent',
  );
  await expect(page.getByTestId('progress-source')).toHaveText('Stored record');
  await expect(page.getByTestId('stage-repair_examined')).toContainText(
    'Repair Examined',
  );
  await expect(page.getByTestId('stage-evidence_exposed')).toHaveAttribute(
    'data-state',
    'current',
  );
  await expect(page.getByTestId('fix-evidence-status')).toHaveText(
    'verified_git',
  );
  await noSerious();
});

test('documented Kiro case and the unverified control (arc backend)', async () => {
  await page.goto(`${arcFrontend}/#/compare/${arc.repair.fix_retest_id}`);
  const show = page.getByTestId('repair-showcase');
  await expect(show).toHaveAttribute('data-documented-case', 'true');
  await expect(show.getByText('RECORDED, NOT LIVE')).toHaveCount(2);
  await expect(show.getByTestId('showcase-documented-note')).toContainText(
    '3f6643e',
  );
  await expect(show.getByTestId('showcase-step-git')).toContainText('833f198');
  await noSerious();
  await page.goto(`${arcFrontend}/#/compare/${arc.control.fix_retest_id}`);
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  await expect(page.getByTestId('repair-showcase')).toHaveCount(0);
  await expect(page.getByTestId('fix-evidence-status')).toHaveText(
    'unverified',
  );
  await expect(page.getByTestId('stage-repair_examined')).toContainText(
    'unverified source change',
  );
});

test('reduced motion: Reveal Reality shows the final state immediately', async ({
  browser,
}) => {
  const ctx = await browser.newContext({ reducedMotion: 'reduce' });
  const p = await ctx.newPage();
  await p.goto('/');
  await p.getByTestId('run-buggy').click();
  const rr = p.getByTestId('report-buggy').getByTestId('reveal-reality');
  await expect(rr).toBeVisible();
  await rr.getByTestId('reveal-reality-button').click();
  await expect(rr).toHaveAttribute('data-complete', 'true', { timeout: 500 });
  await expect(rr.getByTestId('reveal-steps').locator('> li')).toHaveCount(5);
  await ctx.close();
});
