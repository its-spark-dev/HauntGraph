import { test, expect } from '@playwright/test';

/**
 * Placeholder E2E test.
 *
 * It exists so the Playwright runner collects at least one test in this
 * skeleton (`playwright test --list`). It is skipped because there is no app
 * server to serve the frontend yet; the real Investigation journey E2E is
 * implemented in later tasks (16.x) once the UI and a webServer config exist.
 */
test.skip('placeholder: investigation interface renders', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('skeleton-note')).toBeVisible();
});
