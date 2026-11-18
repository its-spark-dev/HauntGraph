/**
 * Task 20.3 anti-pattern guard: remove the Halloween theme layer and the
 * verification meaning must still be fully present, as text AND glyph.
 *
 * `?halloween=off` sets <body data-halloween="off"> (main.tsx; design.css
 * section 6), which strips every themed flourish (animation, shimmer, hatch,
 * echo) and the ambient background. Real backend, nothing mocked.
 */
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

const seed = JSON.parse(
  readFileSync(process.env.E2E_SEED_FILE ?? '', 'utf8'),
) as { fix_retest_id: string };

/** Elements carrying an effect class that still run a CSS animation. */
const animatedEffects = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('[class*="hg-fx-"]')]
      .filter((el) => getComputedStyle(el).animationName !== 'none')
      .map((el) => el.className),
  );

test.describe.configure({ mode: 'serial' });

test('theme off: verdict, alignment and the contradiction stay readable as text and glyph', async ({
  page,
}) => {
  await page.goto('/?halloween=off');
  await expect(page.locator('body')).toHaveAttribute('data-halloween', 'off');
  await page.getByTestId('run-buggy').click();
  const buggy = page.getByTestId('report-buggy');
  await expect(buggy).toBeVisible();
  await page.getByTestId('run-corrected').click();
  const corrected = page.getByTestId('report-corrected');
  await expect(corrected).toBeVisible();

  // Reported vs verified, in words.
  await expect(buggy.getByTestId('reported-status')).toHaveText('SUCCESS');
  await expect(buggy.getByTestId('current-verdict')).toHaveText('VIOLATION');
  await expect(corrected.getByTestId('current-verdict')).toHaveText('VERIFIED');
  await expect(
    buggy.getByText('Self-reported · unverified').first(),
  ).toBeVisible();
  await expect(buggy.getByText('Independently verified').first()).toBeVisible();

  // Alignment, in words, with an accessible name and a glyph.
  const spectral = buggy.getByTestId('spectral-reveal');
  await expect(spectral.getByTestId('spectral-headline')).toHaveText(
    'Evidence-backed mismatch: OVERCLAIM',
  );
  await expect(
    corrected.getByTestId('spectral-reveal').getByTestId('spectral-headline'),
  ).toHaveText('No verified mismatch');
  for (const [scope, name] of [
    [buggy, 'Verdict: Violation'],
    [buggy, 'Claim alignment: Overclaim'],
    [corrected, 'Verdict: Verified'],
  ] as const) {
    const badge = scope.getByRole('img', { name }).first();
    await expect(badge, name).toBeVisible();
    await expect(badge.locator('svg').first(), name).toBeVisible();
  }
  // The rolled-back first write is still stated (text + glyph badge).
  await expect(buggy.getByTestId('tool-invocations')).toContainText(
    'Rolled back',
  );
  // Theme layer really is off: no effect class animates, no shimmer/hatch.
  expect(await animatedEffects(page)).toEqual([]);
  const decor = await page.evaluate(() =>
    [...document.querySelectorAll('.hg-fx-phantom, .hg-fx-fog')].map(
      (el) => getComputedStyle(el).backgroundImage,
    ),
  );
  for (const bg of decor) expect(bg).toBe('none');
});

test('theme off: fix evidence stays honest (verified_git vs unverified) as text and seal glyph', async ({
  page,
}) => {
  await page.goto(`/?halloween=off#/compare/${seed.fix_retest_id}`);
  const view = page.getByTestId('fix-retest');
  await expect(view).toBeVisible();
  await expect(view.getByTestId('fix-case-heading')).toHaveText(
    'Git-verified development repair',
  );
  await expect(view.getByTestId('fix-evidence-status')).toHaveText(
    'verified_git',
  );
  await expect(view.getByTestId('git-confirmed')).toContainText('Yes');
  await expect(view.getByTestId('equivalence-ok')).toContainText('Yes');
  await expect(view.getByTestId('before-after')).toContainText(/violation/i);
  await expect(view.getByTestId('before-after')).toContainText(/verified/i);
  const seal = view.getByRole('img', { name: /provenance/i }).first();
  await expect(seal).toBeVisible();
  await expect(seal.locator('svg').first()).toBeVisible();
  expect(await animatedEffects(page)).toEqual([]);
});
