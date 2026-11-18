/**
 * Task 16.5: before/after comparison with honest fix-evidence labeling, in a
 * real browser against the real backend. Nothing is mocked.
 *
 * Case 1 (verified_git): playwright.config.ts seeds ONE real stored comparison
 * before the backend starts (e2e/support/seed_git_verified.py: a throwaway Git
 * repository, the real scenario runs, the real POST /fix-retest verification).
 * The test opens it by id (GET only) and checks the UI against the API's own
 * response.
 *
 * Case 2 (existing_impls_compared, unverified): made live through the Compare
 * button against the same backend. The public API cannot create case 1, and
 * there is no public path to case 3 (historical) or case 4 (same-implementation
 * rerun); those two are covered by unit tests on stored-shape responses
 * (src/investigation/fixLabeling.test.tsx).
 *
 * Request budget: 3 writes (two runs, one Compare) and a few dozen reads.
 */
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;

interface Seed {
  fix_retest_id: string;
  before_execution_id: string;
  after_execution_id: string;
}
const seed = JSON.parse(
  readFileSync(process.env.E2E_SEED_FILE ?? '', 'utf8'),
) as Seed;

interface ApiComparison {
  fix_retest_id: string;
  fix_case: string;
  fix_evidence_status: string;
  git_confirmed: boolean;
  retest_outcome: string;
  retest_gate_reason: string;
  before: { current_verdict: { verdict: string } };
  after: { current_verdict: { verdict: string } };
  equivalence: { field_details: { field: string; matches: boolean }[] };
}
interface ApiExecution {
  start_ts: string | null;
  end_ts: string | null;
  clock_backing: string;
}
interface ApiEvidence {
  tool_invocations: { attempt_number: number; outcome: string }[];
}

test.describe.configure({ mode: 'serial' });

let page: Page;
const posts: string[] = [];
let firstWriteAt = 0;
const specStart = Date.now();

/**
 * The demo backend allows 10 writes and 120 reads per client per sliding minute
 * and every spec file shares that client. Earlier specs use most of the read
 * budget, and a rendered run costs about a dozen reads, so case 2 starts only once
 * everything before this file has aged out of the window, and the file ends by
 * letting its own requests age out for the specs that follow.
 */
const ageOut = async (since: number) => {
  const wait = 61_000 - (Date.now() - since);
  if (wait > 0) await new Promise((r) => setTimeout(r, wait));
};

const getJson = async <T>(path: string): Promise<T> => {
  const r = await page.request.get(`${backend}${path}`);
  expect(r.ok(), `${path} -> ${r.status()}`).toBe(true);
  return (await r.json()) as T;
};

/** Press a button; if the demo server rate-limits the write (429), wait it out and press again. */
async function writeAction(
  testId: string,
  match: (url: string) => boolean,
): Promise<unknown> {
  for (let attempt = 0; ; attempt++) {
    const response = page.waitForResponse(
      (r) => r.request().method() === 'POST' && match(r.url()),
    );
    await page.getByTestId(testId).click();
    const r = await response;
    if (r.status() !== 429 || attempt >= 2) return r.json();
    await page.waitForTimeout(
      (Number(r.headers()['retry-after'] ?? '60') + 1) * 1000,
    );
  }
}

test.beforeAll(async ({ browser }) => {
  test.setTimeout(200_000);
  page = await (await browser.newContext()).newPage();
  page.on('request', (req) => {
    if (req.method() === 'POST') posts.push(new URL(req.url()).pathname);
  });
});
test.afterAll(async () => {
  test.setTimeout(120_000);
  await page.context().close();
  // Later specs share this client's budget (journey.spec's first test does not
  // wait out a 429), so let this file's requests age out before they start.
  if (firstWriteAt > 0) await ageOut(firstWriteAt);
});

test.describe('case 1: Git-verified development repair, opened by id', () => {
  test.beforeAll(async () => {
    await page.goto(`/#/compare/${seed.fix_retest_id}`);
    await expect(page.getByTestId('fix-retest')).toBeVisible();
  });

  test('verified_git is shown, backed by the server fields, as RECORDED', async () => {
    const api = await getJson<ApiComparison>(
      `/fix-retest/${seed.fix_retest_id}`,
    );
    expect(api.fix_evidence_status).toBe('verified_git');
    expect(api.fix_case).toBe('verified_development_fix');
    expect(api.git_confirmed).toBe(true);

    const view = page.getByTestId('fix-retest');
    await expect(view.getByTestId('fix-case-heading')).toHaveText(
      'Git-verified development repair',
    );
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'verified_git',
    );
    await expect(view.getByTestId('git-confirmed')).toContainText('Yes');
    await expect(view.getByTestId('fix-case-panel')).toHaveAttribute(
      'data-verified',
      'true',
    );
    await expect(
      view.getByText('Verified provenance', { exact: true }),
    ).toBeVisible();
    // Opened from storage: the comparison and both runs are RECORDED, never LIVE.
    await expect(view.getByTestId('origin-badge')).toHaveText('RECORDED');
    for (const kind of ['before', 'after']) {
      await expect(
        page.getByTestId(`report-${kind}`).getByTestId('origin-badge'),
      ).toHaveText('RECORDED');
    }
    await expect(
      page.getByTestId('origin-badge').filter({ hasText: 'LIVE' }),
    ).toHaveCount(0);
    expect(posts).toEqual([]);
  });

  test('before and after verdicts, manifest equivalence, tool attempts and completion basis come from stored records', async () => {
    const api = await getJson<ApiComparison>(
      `/fix-retest/${seed.fix_retest_id}`,
    );
    const view = page.getByTestId('fix-retest');
    await expect(view.getByTestId('side-before')).toContainText(
      new RegExp(api.before.current_verdict.verdict, 'i'),
    );
    await expect(view.getByTestId('side-after')).toContainText(
      new RegExp(api.after.current_verdict.verdict, 'i'),
    );
    expect(api.before.current_verdict.verdict).toBe('VIOLATION');
    expect(api.after.current_verdict.verdict).toBe('VERIFIED');

    // Field-by-field manifest comparison, one row per server field.
    const rows = view.getByTestId('equivalence-table').locator('tbody tr');
    await expect(rows).toHaveCount(api.equivalence.field_details.length);
    for (const f of api.equivalence.field_details) {
      await expect(rows.filter({ hasText: f.field })).toContainText(
        f.matches ? 'Match' : 'Mismatch',
      );
    }

    // Tool attempts side by side: rolled back vs rolled back then committed.
    const before = await getJson<ApiEvidence>(
      `/executions/${seed.before_execution_id}/evidence`,
    );
    const after = await getJson<ApiEvidence>(
      `/executions/${seed.after_execution_id}/evidence`,
    );
    const tools = page
      .getByTestId('difference')
      .locator('tr', { hasText: 'Tool invocations' });
    for (const a of before.tool_invocations)
      await expect(tools).toContainText(`#${a.attempt_number} ${a.outcome}`);
    expect(after.tool_invocations.map((t) => t.outcome)).toEqual(
      expect.arrayContaining(['rolled_back', 'committed']),
    );
    for (const a of after.tool_invocations)
      await expect(tools).toContainText(`#${a.attempt_number} ${a.outcome}`);

    // Retest completion basis: the server's outcome plus the stored start/end.
    const completion = view.getByTestId('retest-completion');
    await expect(completion.getByTestId('retest-outcome')).toContainText(
      api.retest_outcome,
    );
    await expect(completion.getByTestId('retest-outcome')).toContainText(
      api.retest_gate_reason,
    );
    const exec = await getJson<ApiExecution>(
      `/executions/${seed.after_execution_id}`,
    );
    expect(exec.end_ts).not.toBeNull();
    await expect(completion.getByTestId('retest-times')).toContainText(
      exec.start_ts ?? '',
    );
    await expect(completion.getByTestId('retest-times')).toContainText(
      exec.end_ts ?? '',
    );
  });

  test('the manual-clock badge is shown because the server recorded a manual clock', async () => {
    const exec = await getJson<ApiExecution>(
      `/executions/${seed.after_execution_id}`,
    );
    expect(exec.clock_backing).toBe('manual');
    await expect(
      page.getByTestId('fix-retest').getByTestId('lab-time-badge'),
    ).toHaveText('Laboratory time (logical clock, deterministic)');
    await expect(
      page.getByTestId('report-after').getByTestId('lab-time-badge'),
    ).toBeVisible();
  });
});

test.describe('case 2: existing implementations compared, made live', () => {
  let liveId = '';

  test.beforeAll(async () => {
    test.setTimeout(120_000);
    await ageOut(specStart);
    firstWriteAt = Date.now();
  });

  test('Compare stores an unverified comparison labeled as a comparison of existing implementations, LIVE', async () => {
    await page.goto('/');
    await writeAction('run-buggy', (u) => /\/scenarios\/[^/]+\/run$/.test(u));
    await expect(page.getByTestId('report-buggy')).toBeVisible();
    await writeAction('run-corrected', (u) =>
      /\/scenarios\/[^/]+\/run$/.test(u),
    );
    await expect(page.getByTestId('report-corrected')).toBeVisible();

    for (const kind of ['buggy', 'corrected']) {
      const badges = page
        .getByTestId(`report-${kind}`)
        .getByTestId(`badges-${kind}`);
      await expect(badges.getByTestId('origin-badge')).toHaveText('LIVE');
      await expect(badges.getByTestId('lab-time-badge')).toHaveText(
        'Laboratory time (logical clock, deterministic)',
      );
    }
    // No comparison exists until the explicit button is pressed.
    await expect(page.getByTestId('fix-retest')).toHaveCount(0);
    const created = (await writeAction('compare-runs', (u) =>
      u.endsWith('/fix-retest'),
    )) as { fix_retest_id: string };
    liveId = created.fix_retest_id;

    const view = page.getByTestId('fix-retest');
    await expect(view).toBeVisible();
    const api = await getJson<ApiComparison>(`/fix-retest/${liveId}`);
    expect(api.fix_case).toBe('existing_impls_compared');
    expect(api.fix_evidence_status).toBe('unverified');
    expect(api.git_confirmed).toBe(false);

    await expect(view.getByTestId('fix-case-heading')).toContainText(
      'Comparison of existing implementations',
    );
    await expect(view.getByTestId('fix-case-detail')).toContainText(
      'not a live code edit',
    );
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'unverified',
    );
    await expect(view.getByTestId('fix-case-panel')).toHaveAttribute(
      'data-verified',
      'false',
    );
    await expect(
      view.getByText('Unverified provenance', { exact: true }),
    ).toBeVisible();
    await expect(
      view.getByText('Verified provenance', { exact: true }),
    ).toHaveCount(0);
    // verified_git appears nowhere on the page for an unverified comparison.
    expect(await page.locator('body').innerText()).not.toMatch(/verified_git/);
    await expect(view.getByTestId('origin-badge')).toHaveText('LIVE');
    await expect(view.getByTestId('lab-time-badge')).toBeVisible();
    await expect(view.getByTestId('side-before')).toContainText(/violation/i);
    await expect(view.getByTestId('side-after')).toContainText(/verified/i);
    // Exactly one POST for the comparison.
    expect(posts.filter((p) => p === '/fix-retest')).toHaveLength(1);
  });

  test('the same comparison opened by id from the page, by keyboard, is RECORDED and creates nothing', async () => {
    const before = posts.length;
    await page.getByLabel('Comparison id').fill(liveId);
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('compare-stored')).toBeVisible();
    const view = page.getByTestId('fix-retest');
    await expect(view.getByTestId('fix-case-heading')).toContainText(
      'Comparison of existing implementations',
    );
    await expect(view.getByTestId('origin-badge')).toHaveText('RECORDED');
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'unverified',
    );
    expect(await page.locator('body').innerText()).not.toMatch(/verified_git/);
    expect(posts).toHaveLength(before);
  });

  test('an id with nothing stored says so and shows no comparison', async () => {
    await page.goto(`/#/compare/rtt_${'0'.repeat(26)}`);
    await expect(page.getByTestId('compare-missing')).toContainText(
      'No stored comparison',
    );
    await expect(page.getByTestId('fix-retest')).toHaveCount(0);
  });
});
