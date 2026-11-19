import { mkdirSync, mkdtempSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

/**
 * Task 19.3: paced, SILENT screen-capture draft of the three-minute demo.
 *
 * Separate from playwright.config.ts on purpose: the default suite must not
 * record video, and this config's testDir is e2e/video only. Run it with
 * `make video-capture` (or `npx playwright test -c playwright.video.config.ts`).
 *
 * It starts the same local stack as e2e/three_minute_arc.spec.ts, on its own
 * ports so it never collides with a running dev server or the arc spec:
 *   - scripts/demo_arc.py rebuilds the real Kiro repair episode from Git history
 *     into a TEMPORARY database under the output directory (never the local
 *     backend/.hauntgraph-local databases), then
 *   - a backend (unlimited, HAUNTGRAPH_GIT_REPO = the repository root) serves it,
 *   - a Vite server (e2e/support/vite.arc.config.ts, port override) forwards to it.
 *
 * Output (outside the repository): /tmp/hg-video/<timestamp>/ holds the video,
 * one PNG per beat, timings.json and the temporary working database.
 * Overrides: VIDEO_OUT_DIR, VIDEO_BACKEND_PORT (8791), VIDEO_VITE_PORT (5180),
 * VIDEO_REDUCED_MOTION=1, E2E_PYTHON, E2E_CHROMIUM_PATH.
 */
const here = dirname(fileURLToPath(import.meta.url));
const stamp = new Date().toISOString().replace(/[:.]/g, '-');
// Workers re-evaluate this file; the main process publishes its choices.
const outDir = process.env.VIDEO_OUT_DIR ?? join('/tmp/hg-video', stamp);
process.env.VIDEO_OUT_DIR = outDir;
mkdirSync(outDir, { recursive: true });
const workDir =
  process.env.VIDEO_WORK_DIR ?? mkdtempSync(join(outDir, 'work-'));
process.env.VIDEO_WORK_DIR = workDir;

const backendDir = resolve(here, '../backend');
const repoRoot = resolve(here, '..');
const python =
  process.env.E2E_PYTHON ?? resolve(backendDir, '.venv/bin/python');
const backendPort = Number(process.env.VIDEO_BACKEND_PORT ?? '8791');
const vitePort = Number(process.env.VIDEO_VITE_PORT ?? '5180');
const arcFile = join(workDir, 'demo-arc.json');
const arcDb = join(workDir, 'demo-arc.sqlite3');
process.env.VIDEO_ARC_FILE = arcFile;
process.env.VIDEO_BASE_URL = `http://localhost:${vitePort}`;
process.env.VIDEO_REPO_ROOT = repoRoot;

export default defineConfig({
  testDir: './e2e/video',
  // Not *.spec.ts: the default config (testDir ./e2e) must never pick this up.
  testMatch: /.*\.capture\.ts$/,
  outputDir: join(outDir, 'playwright-output'),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  // The paced walk is ~3 minutes plus setup.
  timeout: 420_000,
  reporter: 'list',
  use: {
    baseURL: `http://localhost:${vitePort}`,
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        launchOptions: process.env.E2E_CHROMIUM_PATH
          ? { executablePath: process.env.E2E_CHROMIUM_PATH }
          : {},
      },
    },
  ],
  webServer: [
    {
      command:
        `"${python}" "${resolve(here, '../scripts/demo_arc.py')}" --db "${arcDb}" --manifest-out "${arcFile}" --overwrite && ` +
        `"${python}" -m uvicorn hauntgraph.api.app:create_app --factory --port ${backendPort}`,
      cwd: backendDir,
      env: {
        HAUNTGRAPH_EVIDENCE_DB: arcDb,
        HAUNTGRAPH_GIT_REPO: repoRoot,
        HAUNTGRAPH_LIMITS: 'unlimited',
      },
      url: `http://localhost:${backendPort}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npx vite --config e2e/support/vite.arc.config.ts --port ${vitePort} --strictPort`,
      cwd: here,
      env: {
        VITE_API_BASE_URL: '',
        ARC_BACKEND_URL: `http://localhost:${backendPort}`,
      },
      url: `http://localhost:${vitePort}`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
