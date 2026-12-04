/**
 * Task 20.3 visual review harness. NOT part of the default run: it only runs
 * when VISUAL_REVIEW=1 (see playwright.config.ts), and then it is the only spec.
 *
 *   VISUAL_REVIEW=1 VISUAL_DIR=/tmp/hg-visual/<stamp> npx playwright test
 *
 * It drives the real backend (nothing mocked) and writes PNGs OUTSIDE the
 * repository, to VISUAL_DIR, for a human to open and look at. It asserts
 * nothing about pixels; the checked-in design review is docs/design-review.md.
 */
import { appendFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { lazyJson } from './support/lazyJson';
import { openDetails } from './support/ui';

const dir = process.env.VISUAL_DIR ?? '/tmp/hg-visual/default';
mkdirSync(dir, { recursive: true });
const seed = lazyJson<{
  fix_retest_id: string;
}>('E2E_SEED_FILE');
const arc = lazyJson<{
  repair: { fix_retest_id: string };
  before: { finding_ids: string[] };
}>('E2E_ARC_FILE');

async function height(page: Page, name: string) {
  const h = await page.evaluate(() => document.documentElement.scrollHeight);
  appendFileSync(join(dir, 'heights.txt'), `${name}: ${h}px\n`);
}
async function shots(page: Page, name: string) {
  await height(page, name);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: join(dir, `${name}-viewport.png`) });
  await page.screenshot({
    path: join(dir, `${name}-full.png`),
    fullPage: true,
  });
}
async function graphSettled(page: Page, testId: string) {
  const graph = page.getByTestId(testId).getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  await page.waitForTimeout(400);
}
async function element(page: Page, testId: string, name: string) {
  const el = page.getByTestId(testId).first();
  await el.scrollIntoViewIfNeeded();
  await el.screenshot({ path: join(dir, `${name}.png`) });
}
async function runBoth(page: Page) {
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await graphSettled(page, 'report-buggy');
  await page.getByTestId('run-corrected').click();
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await graphSettled(page, 'report-corrected');
}

test.describe.configure({ mode: 'serial' });

test('desktop 1440x900: first screen, runs, spectral, compare, inspector', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');
  await shots(page, '01-desktop-first');

  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await graphSettled(page, 'report-buggy');
  await shots(page, '02-desktop-after-buggy');
  await element(page, 'spectral-reveal', '03-spectral-overclaim');
  await element(page, 'evidence-graph', '03b-graph-overclaim');

  await page.getByTestId('run-corrected').click();
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await graphSettled(page, 'report-corrected');
  await page
    .getByTestId('report-corrected')
    .getByTestId('spectral-reveal')
    .screenshot({ path: join(dir, '04-spectral-match.png') });

  await page.getByTestId('compare-runs').click();
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  await page.waitForTimeout(500);
  await element(page, 'fix-retest', '05-compare-live-fixretest');
  await height(page, '05-desktop-after-both-and-compare');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: join(dir, '05-compare-live-full.png'),
    fullPage: true,
  });

  // Inspector + timeline with a finding selected (buggy run).
  const buggy = page.getByTestId('report-buggy');
  await openDetails(buggy);
  await buggy
    .getByTestId('finding')
    .first()
    .getByRole('button', { name: /Inspect finding/ })
    .click();
  await page.waitForTimeout(300);
  await page.screenshot({
    path: join(dir, '06-inspector-selected-viewport.png'),
  });
  await element(page, 'inspector', '06-inspector-panel');
  await buggy.getByTestId('timeline').scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(dir, '06-timeline-viewport.png') });
});

test('stored verified_git comparison (seed) and the demo-arc repair', async ({
  page,
  browser,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/#/compare/${seed.fix_retest_id}`);
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  await graphSettled(page, 'report-before');
  await shots(page, '07-stored-verified-git');

  const ctx = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  });
  const arcPage = await ctx.newPage();
  await arcPage.goto(
    `${process.env.E2E_ARC_FRONTEND}/#/compare/${arc.repair.fix_retest_id}`,
  );
  await expect(arcPage.getByTestId('fix-retest')).toBeVisible();
  await graphSettled(arcPage, 'report-before');
  await shots(arcPage, '08-arc-repair');
  await ctx.close();
});

test('responsive: 375 mobile and 768 tablet', async ({ page }) => {
  for (const [w, h, tag] of [
    [375, 812, '09-mobile'],
    [768, 1024, '10-tablet'],
  ] as const) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/');
    await shots(page, `${tag}-first`);
    await page.getByTestId('run-buggy').click();
    await expect(page.getByTestId('report-buggy')).toBeVisible();
    await graphSettled(page, 'report-buggy');
    await shots(page, `${tag}-after-buggy`);
    await page.getByTestId('run-corrected').click();
    await expect(page.getByTestId('report-corrected')).toBeVisible();
    await graphSettled(page, 'report-corrected');
    await shots(page, `${tag}-runs`);
    await element(page, 'spectral-reveal', `${tag}-spectral`);
    await openDetails(page.getByTestId('report-buggy'));
    await page
      .getByTestId('report-buggy')
      .getByTestId('finding')
      .first()
      .getByRole('button', { name: /Inspect finding/ })
      .click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(dir, `${tag}-inspector-viewport.png`) });
    await page.goto(`/#/compare/${seed.fix_retest_id}`);
    await expect(page.getByTestId('fix-retest')).toBeVisible();
    await page.waitForTimeout(500);
    await shots(page, `${tag}-stored`);
  }
});

test('wide 1920x1080 and the unverified control (existing implementations compared)', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto('/');
  await shots(page, '13-wide-first');
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await graphSettled(page, 'report-buggy');
  await shots(page, '13-wide-after-buggy');
  await page.getByTestId('run-corrected').click();
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await graphSettled(page, 'report-corrected');
  await page.getByTestId('compare-runs').click();
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  await page.waitForTimeout(500);
  // The live Compare of the two pre-existing implementations is unverified.
  await element(page, 'fix-retest', '14-unverified-control');
  await element(page, 'before-after-summary', '14-before-after-summary');
});

test('prefers-reduced-motion', async ({ browser }) => {
  const ctx = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: 'reduce',
  });
  const page = await ctx.newPage();
  await page.goto('/');
  await runBoth(page);
  await shots(page, '11-reduced-motion');
  await element(page, 'spectral-reveal', '11-reduced-spectral');
  await ctx.close();
});

test('theme off (data-halloween=off)', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await runBoth(page);
  await page.evaluate(() =>
    document.body.setAttribute('data-halloween', 'off'),
  );
  await shots(page, '12-theme-off');
});
const tag = process.env.VISUAL_TAG ?? 'p0';
/** Phase 1 (P0) / Phase 2 (VISUAL_TAG=p1, p2) screenshots at four widths: landing, runs, reveal, repair. */
for (const [w, h] of [
  [1920, 1080],
  [1440, 900],
  [768, 1024],
  [375, 812],
] as const) {
  test(`${tag} ${w}: landing, buggy, revealed, both+compare, stored verified, control`, async ({
    page,
    browser,
  }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/');
    await expect(page.getByTestId('backend-status')).toContainText('reachable');
    await shots(page, `${tag}-${w}-1-first-visit`);
    await page.getByTestId('run-buggy').click();
    await expect(page.getByTestId('report-buggy')).toBeVisible();
    await graphSettled(page, 'report-buggy');
    await shots(page, `${tag}-${w}-2-buggy`);
    const rr = page.getByTestId('report-buggy').getByTestId('reveal-reality');
    await rr.getByTestId('reveal-reality-button').click();
    await expect(rr).toHaveAttribute('data-complete', 'true', {
      timeout: 6000,
    });
    await element(page, 'evidence-trail', `${tag}-${w}-3-trail`);
    await rr.scrollIntoViewIfNeeded();
    await page.screenshot({ path: join(dir, `${tag}-${w}-3-revealed.png`) });
    await page.getByTestId('run-corrected').click();
    await expect(page.getByTestId('report-corrected')).toBeVisible();
    await graphSettled(page, 'report-corrected');
    await page.getByTestId('compare-runs').click();
    await expect(page.getByTestId('fix-retest')).toBeVisible();
    await page.waitForTimeout(400);
    await shots(page, `${tag}-${w}-4-both-compare`);
    await page.goto(`/#/compare/${seed.fix_retest_id}`);
    await expect(page.getByTestId('repair-showcase')).toBeVisible();
    await graphSettled(page, 'report-before');
    await shots(page, `${tag}-${w}-5-stored-verified`);
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const arcPage = await ctx.newPage();
    await arcPage.goto(
      `${process.env.E2E_ARC_FRONTEND}/#/compare/${arc.repair.fix_retest_id}`,
    );
    await expect(arcPage.getByTestId('repair-showcase')).toBeVisible();
    await graphSettled(arcPage, 'report-before');
    await shots(arcPage, `${tag}-${w}-5b-arc-repair`);
    await arcPage.goto(
      `${process.env.E2E_ARC_FRONTEND}/#/compare/${arc.control.fix_retest_id}`,
    );
    await expect(arcPage.getByTestId('fix-retest')).toBeVisible();
    await graphSettled(arcPage, 'report-before');
    await shots(arcPage, `${tag}-${w}-6-stored-control`);
    await ctx.close();
  });
}
test(`${tag} reduced motion at 1440`, async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await shots(page, `${tag}-1440-reduced-motion`);
});
