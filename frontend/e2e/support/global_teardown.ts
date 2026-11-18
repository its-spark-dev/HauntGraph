import { rmSync } from 'node:fs';

/**
 * Delete the temporary directory that holds every evidence DB, the seed Git
 * repository and the run-gate directory (see playwright.config.ts). Only a path
 * the config itself created (hauntgraph-e2e-*) is removed.
 */
export default function globalTeardown(): void {
  const dir = process.env.E2E_DB_DIR;
  if (dir && /hauntgraph-e2e-[^/]*$/.test(dir)) {
    rmSync(dir, { recursive: true, force: true });
  }
}
