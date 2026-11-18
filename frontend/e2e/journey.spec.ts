import { expect, test } from '@playwright/test';

test('buggy run shows reported SUCCESS beside independent VIOLATION/OVERCLAIM; corrected run verifies', async ({
  page,
}) => {
  await page.goto('/');
  await expect(
    page.getByRole('heading', { level: 1, name: 'HauntGraph' }),
  ).toBeVisible();
  await expect(page.getByText('Laboratory fixture.').first()).toBeVisible();
  await expect(page.getByTestId('backend-status')).toContainText('reachable');

  // Empty state before any run.
  await expect(page.getByText('No executions yet.')).toBeVisible();

  // Buggy run.
  await page.getByTestId('run-buggy').click();
  const buggy = page.getByTestId('report-buggy');
  await expect(buggy).toBeVisible();
  await expect(buggy.getByTestId('reported-status')).toHaveText('SUCCESS');
  await expect(buggy.getByTestId('current-verdict')).toHaveText('VIOLATION');
  await expect(buggy.getByTestId('spectral-reveal')).toHaveAttribute(
    'data-alignment',
    'OVERCLAIM',
  );
  await expect(buggy.getByTestId('alignment-text')).toHaveText('OVERCLAIM');
  await expect(buggy.getByTestId('unmet-condition').first()).toBeVisible();
  await expect(
    buggy.getByTestId('tool-invocations').getByText('Rolled back').first(),
  ).toBeVisible();
  await expect(buggy.getByTestId('observation').first()).toBeVisible();
  await expect(buggy.getByTestId('finding').first()).toBeVisible();
  await expect(buggy.getByText('Verified provenance').first()).toBeVisible();
  await expect(
    buggy.locator('[data-testid="evaluation-history"] tr[data-current="true"]'),
  ).toHaveCount(1);

  // Evidence inspection resolves to the stored record.
  await buggy
    .getByRole('button', { name: /^Inspect observation/ })
    .first()
    .click();
  await expect(buggy.getByTestId('inspector-json')).toContainText(
    '"observation_type"',
  );

  // Graph and timeline from the real endpoints.
  await expect(buggy.getByTestId('evidence-graph')).toBeVisible();
  await expect(buggy.locator('.react-flow__node').first()).toBeVisible();
  await expect(
    buggy.getByTestId('timeline').locator('li').first(),
  ).toBeVisible();

  // Corrected run.
  await page.getByTestId('run-corrected').click();
  const corrected = page.getByTestId('report-corrected');
  await expect(corrected.getByTestId('current-verdict')).toHaveText('VERIFIED');
  await expect(corrected.getByTestId('spectral-reveal')).toHaveAttribute(
    'data-alignment',
    'MATCH',
  );
  await expect(corrected.getByText('No verified mismatch')).toBeVisible();

  // Explanation of the difference, from persisted evidence.
  const diff = page.getByTestId('difference');
  await expect(diff.getByTestId('difference-text')).toContainText('VIOLATION');
  await expect(diff.getByTestId('difference-text')).toContainText('VERIFIED');
  // The comparison is stored only when the user asks for it.
  await expect(diff.getByTestId('fix-retest')).toHaveCount(0);
  await diff.getByTestId('compare-runs').click();
  await expect(diff.getByTestId('fix-retest')).toBeVisible();
  // No Git evidence was supplied, so provenance must not read as verified.
  await expect(diff.getByTestId('fix-retest')).toContainText(
    'Unverified provenance',
  );
});

test('shows a backend-unavailable state when the API cannot be reached', async ({
  page,
}) => {
  await page.route('http://localhost:*/health', (route) => route.abort());
  await page.goto('/');
  const notice = page.getByTestId('error-notice').first();
  await expect(notice).toContainText('Backend unavailable');
});

test('shows a rate-limit message with the retry delay on 429', async ({
  page,
}) => {
  await page.route('**/scenarios/*/run', (route) =>
    route.fulfill({
      status: 429,
      headers: {
        'Retry-After': '9',
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Expose-Headers': 'Retry-After',
      },
      contentType: 'application/json',
      body: JSON.stringify({
        error: { code: 'rate_limited', message: 'slow down' },
      }),
    }),
  );
  await page.goto('/');
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('error-notice')).toContainText(
    'Try again in about 9 seconds',
  );
});

test('design system specimen route is preserved', async ({ page }) => {
  await page.goto('/#/design-system');
  await expect(
    page.getByText('Design system specimen — not product data'),
  ).toBeVisible();
});

test('layout does not scroll horizontally on a narrow screen and respects reduced motion', async ({
  page,
}) => {
  test.setTimeout(200_000);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/');
  // The full suite can exhaust the backend's real per-client write limit by
  // now; wait out a real 429's Retry-After and press again (as other specs do).
  for (let attempt = 0; ; attempt++) {
    const response = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' &&
        /\/scenarios\/[^/]+\/run$/.test(r.url()),
    );
    await page.getByTestId('run-buggy').click();
    const r = await response;
    if (r.status() !== 429 || attempt >= 2) break;
    await page.waitForTimeout(
      (Number(r.headers()['retry-after'] ?? '60') + 1) * 1000,
    );
  }
  await expect(page.getByTestId('current-verdict')).toHaveText('VIOLATION');
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  const widest = await page.evaluate(() =>
    [...document.querySelectorAll('body *')]
      .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1)
      .slice(0, 5)
      .map((el) => `${el.tagName}.${el.className}`),
  );
  expect(overflow, `overflowing: ${widest.join(' | ')}`).toBeLessThanOrEqual(1);
});
