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
 * The MAIN backend is started after `e2e/support/seed_git_verified.py` has stored
 * one real Git-verified comparison in its database (a throwaway Git repository,
 * the real scenario runs and the real POST /fix-retest verification; nothing is
 * mocked), and it runs with HAUNTGRAPH_GIT_REPO pointing at that repository so
 * the stored comparison re-verifies when read. The seed's ids are written to
 * E2E_SEED_FILE for fix_retest_labeling.spec.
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
// Test workers re-evaluate this file, so the main process publishes its
// directory in the environment and workers reuse it (the seed file lives here).
const dbDir =
  process.env.E2E_DB_DIR ?? mkdtempSync(join(tmpdir(), 'hauntgraph-e2e-'));
process.env.E2E_DB_DIR = dbDir;
const backendUrl = `http://localhost:${backendPort}`;
const limitPorts = [1, 2, 3].map((n) => Number(backendPort) + n);
const gitRepoDir = join(dbDir, 'git-repo');
const seedFile = join(dbDir, 'git-verified-seed.json');
process.env.E2E_SEED_FILE = seedFile;
const backendServer = (
  port: number | string,
  env: Record<string, string> = {},
  seed = false,
) => ({
  command:
    (seed
      ? `"${python}" "${resolve(here, 'e2e/support/seed_git_verified.py')}" "${join(dbDir, `evidence-${port}.db`)}" "${gitRepoDir}" "${seedFile}" && `
      : '') +
    `"${python}" -m uvicorn hauntgraph.api.app:create_app --factory --port ${port}`,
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
    backendServer(backendPort, { HAUNTGRAPH_GIT_REPO: gitRepoDir }, true),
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
