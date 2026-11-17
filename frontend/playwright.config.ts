import { defineConfig, devices } from '@playwright/test';

/**
 * Playwright E2E configuration for the HauntGraph frontend skeleton.
 *
 * The test directory and a placeholder spec are wired so the browser E2E
 * runner is collectable (`playwright test --list`). The real Investigation
 * journey tests arrive with the UI in later tasks (16.x). A `webServer` is
 * intentionally NOT configured yet because there is no app server to run in
 * this skeleton; `--list` proves collection without needing a live server.
 */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
