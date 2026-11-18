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
 *  - at_capacity: the cap is 2 concurrent runs. This instance runs the
 *    TEST-ONLY run gate (HAUNTGRAPH_TEST_RUN_GATE_DIR; no endpoint, see
 *    backend/hauntgraph/api/config.py): a run holds its slot until a file
 *    appears in the gate directory. Node fills both slots with held runs, the
 *    UI click gets a real 503 at_capacity, the gate is released, and a
 *    following run succeeds. Nothing is probabilistic.
 *  - demo_storage_full: Node stores 200 runs (the retained-run cap), then the
 *    UI click is refused.
 *  - 413: the real client module in the page sends a body over the 4096 byte cap.
 */
import { readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';

const base = Number(process.env.E2E_BACKEND_PORT ?? '8765');
const PORTS = { rate: base + 1, capacity: base + 2, full: base + 3 };

async function useBackend(page: Page, port: number, clientIdent?: string) {
  await page.route(`http://localhost:${base}/**`, (route) =>
    route.continue({
      url: route.request().url().replace(`:${base}/`, `:${port}/`),
      // Optional distinct client identity (honoured from the trusted loopback
      // peer), so repeated runs do not share one rate-limit allowance.
      ...(clientIdent
        ? {
            headers: {
              ...route.request().headers(),
              'x-forwarded-for': clientIdent,
            },
          }
        : {}),
    }),
  );
}

const gateDir = process.env.E2E_RUN_GATE_DIR ?? '';
const clearGate = () => {
  for (const f of readdirSync(gateDir))
    rmSync(join(gateDir, f), { force: true });
};

const run = (port: number, ident: string, seed: number) =>
  fetch(`http://127.0.0.1:${port}/scenarios/phantom_success/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Forwarded-For': ident },
    body: JSON.stringify({ impl: 'buggy', fault: 'on', seed }),
  });

test('real 429: the UI shows the delay from the server Retry-After header', async ({
  page,
}, testInfo) => {
  // A distinct client identity per repeat keeps --repeat-each independent.
  await useBackend(page, PORTS.rate, `10.4.${testInfo.repeatEachIndex}.1`);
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
  // Announced to assistive technology: it is an alert with plain text.
  await expect(notice).toHaveAttribute('role', 'alert');
  await expect(notice).toContainText('Too many requests');
  await expect(notice).toContainText(
    `Try again in about ${retryAfter} second${retryAfter === 1 ? '' : 's'}`,
  );
});

test('real 503 at_capacity: both run slots held, the UI is refused, then recovers', async ({
  page,
}, testInfo) => {
  expect(gateDir, 'E2E_RUN_GATE_DIR is set by playwright.config.ts').not.toBe(
    '',
  );
  clearGate();
  const ident = (n: number) => `10.3.${testInfo.repeatEachIndex}.${n}`;
  await useBackend(page, PORTS.capacity, ident(250));
  await page.goto('/');
  await expect(page.getByTestId('backend-status')).toContainText('reachable');

  // Fill both slots with runs the gate holds open. A request that finds the
  // slots full returns 503 at once, so one 503 proves two runs are held.
  const held: Promise<Response>[] = [run(PORTS.capacity, ident(1), 1)];
  held.push(run(PORTS.capacity, ident(2), 2));
  let sawFull = false;
  for (let n = 3; n < 9 && !sawFull; n++) {
    const probe = run(PORTS.capacity, ident(n), n);
    const first = await Promise.race([
      probe,
      new Promise<null>((r) => setTimeout(() => r(null), 1000)),
    ]);
    if (first === null)
      held.push(probe); // took a slot and is held
    else {
      expect(first.status, 'only a full server answers a gated run').toBe(503);
      sawFull = true;
    }
  }
  expect(sawFull, 'the slots never filled').toBe(true);

  try {
    const [response] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/scenarios/')),
      page.getByTestId('run-buggy').click(),
    ]);
    expect(response.status()).toBe(503);
    expect((await response.json()).error.code).toBe('at_capacity');
    expect(response.headers()['retry-after']).toBe('2');
    const notice = page.getByTestId('error-notice');
    await expect(notice).toHaveAttribute('role', 'alert');
    await expect(notice).toContainText('Demo is at capacity');
    await expect(notice).toContainText('Try again in about 2 seconds');
    await expect(page.getByTestId('report-buggy')).toHaveCount(0);
  } finally {
    // Release the gate (also on failure, so no run is left blocked).
    writeFileSync(join(gateDir, 'release'), '');
  }
  // Exactly two runs were admitted (the slot count); the rest were refused. Which
  // requests won the slots depends on arrival order, which the test does not control.
  const statuses = (await Promise.all(held)).map((r) => r.status).sort();
  expect(statuses.filter((c) => c === 200)).toHaveLength(2);
  expect(statuses.filter((c) => c !== 200).every((c) => c === 503)).toBe(true);

  // Slots are free again: the same click now produces a report.
  await page.getByTestId('run-buggy').click();
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  await expect(page.getByTestId('current-verdict')).toHaveText('VIOLATION');
  clearGate();
});

test('real 503 demo_storage_full once the retained-run cap is reached', async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  // 200 = max_retained_runs in the public_demo profile (limits.py).
  // Idempotent under --repeat-each: stop once the server reports it is full.
  for (let i = 0; i < 200; i++) {
    const r = await run(PORTS.full, `10.2.${Math.floor(i / 200)}.${i}`, i);
    if (r.status === 503) break; // already full from an earlier repeat
    expect(r.status, `seed run ${i}`).toBe(200);
  }
  await useBackend(page, PORTS.full, `10.5.${testInfo.repeatEachIndex}.1`);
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
}, testInfo) => {
  await useBackend(page, PORTS.full, `10.6.${testInfo.repeatEachIndex}.1`);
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
