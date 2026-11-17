import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

/**
 * Playwright E2E configuration.
 *
 * Real servers are launched, nothing is mocked:
 *   1. the FastAPI backend (uvicorn app factory) on a fresh temporary
 *      evidence database (HAUNTGRAPH_EVIDENCE_DB), using backend/.venv;
 *   2. three more instances of the same backend, each with its own empty
 *      database, for the public-demo limit tests (429, 503 at_capacity,
 *      413, 503 demo_storage_full). They use the DEFAULT public_demo limits
 *      (backend/hauntgraph/api/limits.py has no env var for individual caps);
 *      HAUNTGRAPH_TRUSTED_PROXIES lets the test harness (not the browser)
 *      present many client identities;
 *   3. the Vite dev server on :5173 (the only origin the backend's CORS allows),
 *      pointed at the first backend via VITE_API_BASE_URL.
 *
 * Install the browser with `npx playwright install chromium`.
 * Overrides: E2E_BACKEND_PORT (default 8765; the limit instances use the next
 * three ports), E2E_PYTHON (default backend/.venv/bin/python), and the
 * optional E2E_CHROMIUM_PATH (use another browser executable).
 */
const here = dirname(fileURLToPath(import.meta.url));
const backendPort = process.env.E2E_BACKEND_PORT ?? '8765';
const backendDir = resolve(here, '../backend');
const python =
  process.env.E2E_PYTHON ?? resolve(backendDir, '.venv/bin/python');
const dbDir = mkdtempSync(join(tmpdir(), 'hauntgraph-e2e-'));
const backendUrl = `http://localhost:${backendPort}`;
const limitPorts = [1, 2, 3].map((n) => Number(backendPort) + n);
const backendServer = (
  port: number | string,
  env: Record<string, string> = {},
) => ({
  command: `"${python}" -m uvicorn hauntgraph.api.app:create_app --factory --port ${port}`,
  cwd: backendDir,
  env: {
    HAUNTGRAPH_EVIDENCE_DB: join(dbDir, `evidence-${port}.db`),
    ...env,
  },
  url: `http://localhost:${port}/health`,
  reuseExistingServer: false,
  timeout: 60_000,
});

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
    backendServer(backendPort),
    ...limitPorts.map((port) =>
      backendServer(port, {
        HAUNTGRAPH_LIMITS: 'public_demo',
        HAUNTGRAPH_TRUSTED_PROXIES: '127.0.0.1,::1',
      }),
    ),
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
