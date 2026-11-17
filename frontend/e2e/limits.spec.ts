/**
 * Public-demo limits against REAL backends (Task 16.1, review item D.2).
 *
 * Each test talks to its own backend instance (see playwright.config.ts) with
 * the default public_demo limits and an empty evidence database. The page's own
 * API origin (:8765) is forwarded to that instance with `route.continue`, so
 * the response is the server's, headers included; nothing is fulfilled by the
 * test. Load is generated from Node with distinct X-Forwarded-For identities
 * (honoured only from the trusted loopback peer), so it never consumes the
 * browser's own rate-limit allowance.
 *
 * Why these shapes (the backend has no env var for individual caps):
 *  - 429: 10 cheap invalid POSTs from the page spend the write allowance (10 per
 *    60 s per client); the 11th request is the UI's own Run click.
 *  - at_capacity: the cap is 2 concurrent runs and a run takes a few ms, so
 *    Node keeps many runs in flight while the UI clicks Run (probabilistic,
 *    bounded retries, within the browser's 10 writes/min allowance).
 *  - demo_storage_full: Node stores 200 runs (the retained-run cap), then the
 *    UI click is refused.
 *  - 413: the real client module in the page sends a body over the 4096 byte cap.
 */
import { expect, test, type Page } from '@playwright/test';

const base = Number(process.env.E2E_BACKEND_PORT ?? '8765');
const PORTS = { rate: base + 1, capacity: base + 2, full: base + 3 };

async function useBackend(page: Page, port: number) {
  await page.route(`http://localhost:${base}/**`, (route) =>
    route.continue({
      url: route.request().url().replace(`:${base}/`, `:${port}/`),
    }),
  );
}

const run = (port: number, ident: string, seed: number) =>
  fetch(`http://127.0.0.1:${port}/scenarios/phantom_success/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Forwarded-For': ident },
    body: JSON.stringify({ impl: 'buggy', fault: 'on', seed }),
  });

test('real 429: the UI shows the delay from the server Retry-After header', async ({
  page,
}) => {
  await useBackend(page, PORTS.rate);
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');
  // Spend the write allowance from the browser's own client identity.
  const statuses = await page.evaluate(async (api) => {
    const out: number[] = [];
    for (let i = 0; i < 10; i++) {
      const r = await fetch(`${api}/scenarios/phantom_success/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
      });
      out.push(r.status);
    }
    return out;
  }, `http://localhost:${base}`);
  expect(statuses.every((s) => s === 400)).toBe(true);

  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/scenarios/')),
    page.getByTestId('run-buggy').click(),
  ]);
  expect(response.status()).toBe(429);
  const retryAfter = Number(response.headers()['retry-after']);
  expect(retryAfter).toBeGreaterThan(0);
  expect(retryAfter).toBeLessThanOrEqual(60);
  const notice = page.getByTestId('error-notice');
  await expect(notice).toContainText('Too many requests');
  await expect(notice).toContainText(
    `Try again in about ${retryAfter} second${retryAfter === 1 ? '' : 's'}`,
  );
});

test('real 503 at_capacity: shown while runs are in flight', async ({
  page,
}) => {
  await useBackend(page, PORTS.capacity);
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');

  let stop = false;
  let seed = 0;
  const loop = async (n: number) => {
    while (!stop) await run(PORTS.capacity, `10.1.0.${n}`, seed++ % 1000);
  };
  const loaders = Array.from({ length: 16 }, (_, n) => loop(n + 1));
  try {
    let shown = false;
    // The browser may send 10 writes/min; stay below that.
    for (let attempt = 0; attempt < 8 && !shown; attempt++) {
      await page.getByTestId('run-buggy').click();
      const notice = page.getByTestId('error-notice');
      await expect(
        notice.or(page.getByTestId('report-buggy')).first(),
      ).toBeVisible();
      shown = await notice.isVisible();
    }
    expect(shown, 'the UI never hit a busy server in 8 tries').toBe(true);
  } finally {
    stop = true;
    await Promise.all(loaders);
  }
  const notice = page.getByTestId('error-notice');
  await expect(notice).toContainText('Demo is at capacity');
  // The server sends Retry-After: 2 with this error.
  await expect(notice).toContainText('Try again in about 2 seconds');
});

test('real 503 demo_storage_full once the retained-run cap is reached', async ({
  page,
}) => {
  test.setTimeout(120_000);
  // 200 = max_retained_runs in the public_demo profile (limits.py).
  for (let i = 0; i < 200; i++) {
    const r = await run(PORTS.full, `10.2.${Math.floor(i / 200)}.${i}`, i);
    expect(r.status, `seed run ${i}`).toBe(200);
  }
  await useBackend(page, PORTS.full);
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/scenarios/')),
    page.getByTestId('run-buggy').click(),
  ]);
  expect(response.status()).toBe(503);
  expect((await response.json()).error.code).toBe('demo_storage_full');
  const notice = page.getByTestId('error-notice');
  await expect(notice).toContainText('Demo storage is full');
  // The refused run produced no report.
  await expect(page.getByTestId('report-buggy')).toHaveCount(0);
});

test('real 413: a body over the size cap is refused and described', async ({
  page,
}) => {
  await useBackend(page, PORTS.full);
  await page.goto('/');
  const result = await page.evaluate(async () => {
    const { api, ApiError } = await import('/src/api/client.ts');
    const { describeError } = await import('/src/api/describeError.ts');
    try {
      // 5000 bytes of padding: over the 4096 byte public_demo cap.
      await api.runScenario({
        impl: 'buggy',
        padding: 'x'.repeat(5000),
      } as never);
      return { ok: true as const };
    } catch (e) {
      return {
        ok: false as const,
        isApiError: e instanceof ApiError,
        status: (e as InstanceType<typeof ApiError>).status,
        code: (e as InstanceType<typeof ApiError>).code,
        title: describeError(e).title,
      };
    }
  });
  expect(result).toEqual({
    ok: false,
    isApiError: true,
    status: 413,
    code: 'request_too_large',
    title: 'Request too large',
  });
});
