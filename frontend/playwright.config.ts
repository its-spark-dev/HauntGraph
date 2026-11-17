import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

/**
 * Playwright E2E configuration.
 *
 * Two real servers are launched, nothing is mocked:
 *   1. the FastAPI backend (uvicorn app factory) on a fresh temporary
 *      evidence database (HAUNTGRAPH_EVIDENCE_DB), using backend/.venv;
 *   2. the Vite dev server on :5173 (the only origin the backend's CORS allows),
 *      pointed at that backend via VITE_API_BASE_URL.
 *
 * Overrides: E2E_BACKEND_PORT (default 8765), E2E_PYTHON (default
 * backend/.venv/bin/python), E2E_CHROMIUM_PATH (browser executable).
 */
const here = dirname(fileURLToPath(import.meta.url));
const backendPort = process.env.E2E_BACKEND_PORT ?? '8765';
const backendDir = resolve(here, '../backend');
const python =
  process.env.E2E_PYTHON ?? resolve(backendDir, '.venv/bin/python');
const dbDir = mkdtempSync(join(tmpdir(), 'hauntgraph-e2e-'));
const backendUrl = `http://localhost:${backendPort}`;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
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
      use: {
        ...devices['Desktop Chrome'],
        // Optional: use an already-installed Chromium instead of the revision
        // this Playwright version expects.
        launchOptions: process.env.E2E_CHROMIUM_PATH
          ? { executablePath: process.env.E2E_CHROMIUM_PATH }
          : {},
      },
    },
  ],
  webServer: [
    {
      command: `"${python}" -m uvicorn hauntgraph.api.app:create_app --factory --port ${backendPort}`,
      cwd: backendDir,
      env: { HAUNTGRAPH_EVIDENCE_DB: join(dbDir, 'evidence.db') },
      url: `${backendUrl}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: 'npm run dev -- --strictPort',
      cwd: here,
      env: { VITE_API_BASE_URL: backendUrl },
      url: 'http://localhost:5173',
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
