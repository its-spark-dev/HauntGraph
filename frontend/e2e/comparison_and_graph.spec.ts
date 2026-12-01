/**
 * Task 16.2: comparison panels and the evidence graph, in a real browser
 * against the real backend. Nothing is mocked. Expected values come from the
 * API responses the test fetches itself (GET /graph, /evidence,
 * /fix-retest/{id}), so the UI is checked against the stored records.
 *
 * The Fault_Lab scenario never leaves a window open, so PENDING is not
 * reachable here; it is covered by unit tests with a stored-shape response
 * (src/investigation/investigation.test.tsx).
 */
import { expect, test, type Page } from '@playwright/test';
import { showCompleteGraph } from './support/ui';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;

const ROLE_LABEL: Record<string, string> = {
  source: 'Source record',
  reported_claim: 'Agent report (untrusted)',
  agent_tool_event: 'Agent tool event',
  independent_observation: 'Independent observation',
  derived_finding: 'Derived finding',
  derived_verdict: 'Derived verdict',
  derived_alignment: 'Derived alignment',
};

interface ApiNode {
  id: string;
  kind: string;
  evidence_role: string;
  is_current?: boolean | null;
  data: Record<string, unknown>;
}
interface ApiGraph {
  nodes: ApiNode[];
  edges: { id: string; source: string; target: string; relation: string }[];
}

test.describe.configure({ mode: 'serial' });

let page: Page;
const ids: { buggy: string; corrected: string; fixRetest: string } = {
  buggy: '',
  corrected: '',
  fixRetest: '',
};
const posts: string[] = [];
const gets: string[] = [];

/** Press a button and return the JSON body of the POST it sends. */
async function writeAction(
  testId: string,
  match: (url: string) => boolean,
): Promise<unknown> {
  const response = page.waitForResponse(
    (r) => r.request().method() === 'POST' && match(r.url()),
  );
  await page.getByTestId(testId).click();
  return (await response).json();
}

async function graphOf(id: string): Promise<ApiGraph> {
  const r = await page.request.get(`${backend}/executions/${id}/graph`);
  expect(r.ok()).toBe(true);
  return (await r.json()) as ApiGraph;
}

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  page.on('request', (req) => {
    const u = new URL(req.url());
    if (u.pathname.startsWith('/fix-retest')) {
      (req.method() === 'POST' ? posts : gets).push(u.pathname);
    }
  });
  await page.goto('/');
});

test.afterAll(async () => {
  await page.context().close();
});

test('before any run: an explicit empty state, no panels, no comparison', async () => {
  await expect(page.getByText('No executions yet.')).toBeVisible();
  await expect(page.locator('.hg-panel')).toHaveCount(0);
  await expect(page.getByTestId('compare-runs')).toHaveCount(0);
  await expect(page.locator('.react-flow')).toHaveCount(0);
});

test('buggy run: two labeled panels with the reported claim apart from the verdict', async () => {
  const ref = (await writeAction('run-buggy', (u) =>
    /\/scenarios\/[^/]+\/run$/.test(u),
  )) as { execution_id: string };
  ids.buggy = ref.execution_id;
  const report = page.getByTestId('report-buggy');
  await expect(report).toBeVisible();

  const reported = report.locator('.hg-panel[data-variant="reported-claim"]');
  const verified = report.locator('.hg-panel[data-variant="verified-outcome"]');
  await expect(reported).toHaveCount(1);
  await expect(verified).toHaveCount(1);
  await expect(reported).toContainText('Self-reported · unverified');
  await expect(reported.getByRole('heading')).toHaveText(
    'Buggy: agent reported',
  );
  await expect(verified).toContainText('Independently verified');
  await expect(verified.getByRole('heading')).toHaveText(
    'Buggy: independently verified',
  );
  await expect(reported.getByTestId('reported-status')).toHaveText('SUCCESS');
  await expect(verified.getByTestId('current-verdict')).toHaveText('VIOLATION');
  await expect(report.getByTestId('alignment-text')).toHaveText('OVERCLAIM');
  // Neither panel borrows the other's content.
  await expect(reported.getByTestId('current-verdict')).toHaveCount(0);
  await expect(verified.getByTestId('reported-status')).toHaveCount(0);
  await expect(report.getByText('Laboratory fixture.').first()).toBeVisible();
  await expect(report.getByTestId('pending-notice')).toHaveCount(0);
});

test('corrected run shows the failed write and the successful retry', async () => {
  const ref = (await writeAction('run-corrected', (u) =>
    /\/scenarios\/[^/]+\/run$/.test(u),
  )) as { execution_id: string };
  ids.corrected = ref.execution_id;
  const report = page.getByTestId('report-corrected');
  await expect(report.getByTestId('current-verdict')).toHaveText('VERIFIED');
  await expect(report.getByTestId('alignment-text')).toHaveText('MATCH');

  const apiEvidence = (await (
    await page.request.get(`${backend}/executions/${ids.corrected}/evidence`)
  ).json()) as {
    tool_invocations: { id: string; attempt_number: number; outcome: string }[];
  };
  const attempts = apiEvidence.tool_invocations;
  expect(attempts.map((t) => t.outcome)).toEqual(
    expect.arrayContaining(['rolled_back', 'committed']),
  );
  const rows = report.getByTestId('tool-invocations').locator('tbody tr');
  await expect(rows).toHaveCount(attempts.length);
  for (const t of attempts) {
    const row = rows.filter({ hasText: t.id });
    await expect(row).toHaveCount(1);
  }
  await expect(rows.filter({ hasText: 'Rolled back' })).toHaveCount(
    attempts.filter((t) => t.outcome === 'rolled_back').length,
  );
  await expect(rows.filter({ hasText: 'Committed' })).toHaveCount(
    attempts.filter((t) => t.outcome === 'committed').length,
  );
});

for (const kind of ['buggy', 'corrected'] as const) {
  test(`${kind} graph: nodes and edges are exactly the API's, ToolInvocation nodes included`, async () => {
    const api = await graphOf(ids[kind]);
    // The default view is the key evidence path; this test checks the
    // complete graph, so switch to it first.
    await showCompleteGraph(page.getByTestId(`report-${kind}`));
    const graph = page
      .getByTestId(`report-${kind}`)
      .getByTestId('evidence-graph');
    await expect(graph.locator('.react-flow__node')).toHaveCount(
      api.nodes.length,
    );
    await expect(graph.locator('.react-flow__edge')).toHaveCount(
      api.edges.length,
    );
    const rendered = await graph
      .locator('.react-flow__node')
      .evaluateAll((els) => els.map((e) => e.getAttribute('data-id')));
    expect(rendered.sort()).toEqual(api.nodes.map((n) => n.id).sort());

    const tools = api.nodes.filter((n) => n.kind === 'tool_invocation');
    expect(tools.length).toBeGreaterThanOrEqual(kind === 'corrected' ? 2 : 1);
    for (const t of tools) {
      const node = graph.locator(`.react-flow__node[data-id="${t.id}"]`);
      // Plain-language kind label (the stored kind stays in the aria name).
      await expect(node).toContainText('Agent tool call');
      await expect(node).toContainText(ROLE_LABEL[t.evidence_role]);
    }
    // Every node names its kind and evidence role in text; verdict and
    // alignment nodes also say whether they are current or historical.
    for (const n of api.nodes) {
      const node = graph.locator(`.react-flow__node[data-id="${n.id}"]`);
      await expect(node).toContainText(ROLE_LABEL[n.evidence_role]);
      if (n.is_current === true) await expect(node).toContainText('current');
      if (n.is_current === false)
        await expect(node).toContainText('historical');
    }
    // Edge labels are the API relation names, nothing invented.
    const labels = await graph
      .locator('.react-flow__edge-text')
      .evaluateAll((els) => els.map((e) => e.textContent));
    expect(labels.sort()).toEqual(api.edges.map((e) => e.relation).sort());
    // The text alternative lists the same relation names.
    const details = page
      .getByTestId(`report-${kind}`)
      .locator('details', { hasText: 'Graph as text' });
    await details.locator('summary').click();
    const items = details
      .getByRole('list', { name: 'Graph relationships' })
      .getByRole('listitem');
    await expect(items).toHaveCount(api.edges.length);
    for (const rel of new Set(api.edges.map((e) => e.relation))) {
      await expect(items.filter({ hasText: rel }).first()).toBeVisible();
    }
  });
}

test('clicking a stored graph node shows that record in the inspector', async () => {
  const report = page.getByTestId('report-buggy');
  const api = await graphOf(ids.buggy);
  const obs = api.nodes.find((n) => n.kind === 'observation')!;
  const graph = report.getByTestId('evidence-graph');
  await graph.locator(`.react-flow__node[data-id="${obs.id}"]`).click();
  const inspector = report.getByTestId('inspector');
  await expect(inspector).toContainText(`Record id: ${obs.id}`);
  await expect(inspector.getByTestId('inspector-json')).toContainText(
    `"id": "${obs.id}"`,
  );
  await expect(inspector.getByTestId('inspector-json')).toContainText(
    `"observation_type": "${String(obs.data['observation_type'])}"`,
  );
  // The same record, fetched directly from the evidence endpoint.
  const evidence = (await (
    await page.request.get(`${backend}/executions/${ids.buggy}/evidence`)
  ).json()) as { observations: { id: string; source: string }[] };
  const stored = evidence.observations.find((o) => o.id === obs.id)!;
  await expect(inspector.getByTestId('inspector-json')).toContainText(
    `"source": "${stored.source}"`,
  );
});

test('Enter and Space on a focused node inspect its stored record', async () => {
  await graphSettledBuggy();
  const report = page.getByTestId('report-buggy');
  const api = await graphOf(ids.buggy);
  const graph = report.getByTestId('evidence-graph');
  const tool = api.nodes.find((n) => n.kind === 'tool_invocation')!;
  const finding = api.nodes.find((n) => n.kind === 'finding')!;
  const inspector = report.getByTestId('inspector');

  await graph.locator(`.react-flow__node[data-id="${tool.id}"]`).focus();
  await page.keyboard.press('Enter');
  await expect(inspector).toContainText(`Record id: ${tool.id}`);
  await expect(inspector.getByTestId('inspector-json')).toContainText(
    `"tool_name": "${String(tool.data['tool_name'])}"`,
  );

  await graphSettledBuggy();
  await graph.locator(`.react-flow__node[data-id="${finding.id}"]`).focus();
  await page.keyboard.press('Space');
  await expect(inspector).toContainText(`Record id: ${finding.id}`);
  await expect(inspector.getByTestId('inspector-json')).toContainText(
    `"id": "${finding.id}"`,
  );

  // The execution and contract-condition nodes open too.
  for (const kind of ['execution', 'contract_condition']) {
    const node = api.nodes.find((n) => n.kind === kind)!;
    await graphSettledBuggy();
    await graph.locator(`.react-flow__node[data-id="${node.id}"]`).focus();
    await page.keyboard.press('Enter');
    await expect(inspector).toContainText(`Record id: ${node.id}`);
  }
});

async function graphSettledBuggy() {
  const api = await graphOf(ids.buggy);
  const graph = page.getByTestId('report-buggy').getByTestId('evidence-graph');
  await expect(graph.locator('.react-flow__node')).toHaveCount(
    api.nodes.length,
  );
  await expect(graph.locator('.react-flow__edge')).toHaveCount(
    api.edges.length,
  );
}

test('comparison is created once, on request, and read back by its stored id', async () => {
  const diff = page.getByTestId('difference');
  await expect(diff).toBeVisible();
  // Two runs exist, but nothing was compared until the user asks.
  expect(posts).toEqual([]);
  await expect(diff.getByTestId('fix-retest')).toHaveCount(0);
  await expect(diff.getByText('No comparison has been stored')).toBeVisible();

  const created = (await writeAction('compare-runs', (u) =>
    u.endsWith('/fix-retest'),
  )) as { fix_retest_id: string };
  ids.fixRetest = created.fix_retest_id;
  const view = diff.getByTestId('fix-retest');
  await expect(view).toBeVisible();
  await expect(view).toContainText(`Fix retest id: ${ids.fixRetest}`);

  // The comparison shown is the one stored under that id.
  expect(gets).toContain(`/fix-retest/${ids.fixRetest}`);
  const stored = (await (
    await page.request.get(`${backend}/fix-retest/${ids.fixRetest}`)
  ).json()) as {
    fix_evidence_status: string;
    source_changed: boolean;
    git_confirmed: boolean;
    before: { current_verdict: { verdict: string } };
    after: { current_verdict: { verdict: string } };
    equivalence: { field_details: { field: string; matches: boolean }[] };
  };
  const sides = view.getByTestId('fix-retest-sides');
  await expect(sides.locator('tbody tr').nth(0)).toContainText(
    stored.before.current_verdict.verdict,
  );
  await expect(sides.locator('tbody tr').nth(1)).toContainText(
    stored.after.current_verdict.verdict,
  );
  await expect(view.getByTestId('fix-evidence-status')).toHaveText(
    stored.fix_evidence_status,
  );
  await expect(view.getByTestId('source-changed')).toContainText(
    stored.source_changed ? 'Yes' : 'No',
  );
  const eq = view.getByTestId('equivalence-table').locator('tbody tr');
  await expect(eq).toHaveCount(stored.equivalence.field_details.length);
  for (const f of stored.equivalence.field_details) {
    await expect(eq.filter({ hasText: f.field })).toContainText(
      f.matches ? 'Match' : 'Mismatch',
    );
  }
  // No Git evidence was supplied: the UI must not read as a verified fix.
  if (stored.fix_evidence_status !== 'verified_git') {
    await expect(view).toContainText('Unverified provenance');
    await expect(view).not.toContainText('Verified provenance');
  }
});

test('refocusing and re-reading the page never creates another comparison', async () => {
  await page.evaluate(() => {
    window.dispatchEvent(new Event('blur'));
    document.dispatchEvent(new Event('visibilitychange'));
    window.dispatchEvent(new Event('focus'));
  });
  await page.waitForTimeout(500);
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  expect(posts).toEqual(['/fix-retest']);
});
