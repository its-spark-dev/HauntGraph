import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

/**
 * Vite dev server for the three-minute-arc E2E only (port 5174).
 *
 * The backend's CORS allows only http://localhost:5173, which belongs to the
 * server of the other specs (pointed at their backend). The arc has its own
 * backend with its own evidence database, so this server serves the same
 * frontend source and forwards the API paths to it. The browser talks to its
 * own origin (VITE_API_BASE_URL is empty), so CORS is not involved. The proxy
 * adds nothing and changes nothing; it only forwards.
 */
const target = process.env.ARC_BACKEND_URL ?? 'http://localhost:8769';
const apiPaths = [
  '/health',
  '/healthz',
  '/executions',
  '/fix-retest',
  '/scenarios',
  '/contracts',
];

export default defineConfig({
  plugins: [react()],
  // A cache of its own: two dev servers must not rewrite one dependency cache.
  cacheDir: 'node_modules/.vite-arc',
  optimizeDeps: { include: ['@xyflow/react'] },
  server: {
    port: 5174,
    proxy: Object.fromEntries(
      apiPaths.map((p) => [p, { target, changeOrigin: true }]),
    ),
  },
});
