/**
 * First-time-judge usability polish, in a real browser against the REAL
 * backend. Nothing is mocked: every expectation is read from the API by the
 * test itself (/evidence, /verdict, /graph, /events) and compared with what
 * the page shows.
 *
 * Covers: the 10-second first screen, plain-language OVERCLAIM wording,
 * keyboard-operable collapsible detail with every record still inspectable,
 * the key evidence path (only API edges) and the complete graph on demand,
 * human timeline labels with the laboratory-clock note, and the before/after
 * summary near the top.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';
import { lazyJson } from './support/lazyJson';
import { openDetails, showCompleteGraph } from './support/ui';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;
const seed = lazyJson<{ fix_retest_id: string }>('E2E_SEED_FILE');

interface ApiGraph {
  nodes: { id: string; kind: string }[];
  edges: { id: string; source: string; target: string; relation: string }[];
  current: { verdict_record_id: string; alignment_record_id: string };
}
interface ApiEvidence {
  claims: { id: string; reported_status: string }[];
  tool_invocations: {
    id: string;
    tool_name: string;
    attempt_number: number;
    outcome: string;
  }[];
  observations: { id: string; observation_type: string }[];
  findings: { id: string; observation_ids: string[] }[];
}
interface ApiEvents {
  events: {
    record_id: string;
    kind: string;
    logical_time: string;
    time_basis: string;
    ingestion_seq: number | null;
  }[];
}

test.describe.configure({ mode: 'serial' });
let page: Page;
const ids = { buggy: '', corrected: '' };

async function api<T>(path: string): Promise<T> {
  const r = await page.request.get(`${backend}${path}`);
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
}
async function run(kind: 'buggy' | 'corrected'): Promise<string> {
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === 'POST' &&
      /\/scenarios\/[^/]+\/run$/.test(r.url()),
  );
  await page.getByTestId(`run-${kind}`).click();
  return ((await (await response).json()) as { execution_id: string })
    .execution_id;
}
async function graphSettled(report: Locator) {
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
}
/** True when the element's whole box starts inside the viewport. */
async function startsInViewport(l: Locator): Promise<boolean> {
  const box = await l.boundingBox();
  const vp = page.viewportSize()!;
  return !!box && box.y >= 0 && box.y + box.height <= vp.height;
}

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
});
test.afterAll(async () => {
  await page.context().close();
});

test('first screen after Run Buggy: headline, reported SUCCESS, independent VIOLATION and a plain OVERCLAIM explanation, all inside 1440x900', async () => {
  await expect(
    page.getByRole('heading', { level: 1, name: 'HauntGraph' }),
  ).toBeVisible();
  await expect(page.locator('#inv-lede')).toContainText('independent check');
  ids.buggy = await run('buggy');
  const report = page.getByTestId('report-buggy');
  await expect(report.getByTestId('result-headline')).toBeVisible();
  await graphSettled(report);
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  const claimed = evidence.claims[0].reported_status.toUpperCase();
  // The sentence is built from the stored claim and observations.
  await expect(report.getByTestId('result-headline')).toContainText(
    `The agent reported ${claimed}, but an independent check found no committed row`,
  );
  await expect(report.getByTestId('reported-status')).toHaveText(claimed);
  await expect(report.getByTestId('current-verdict')).toHaveText('VIOLATION');
  await expect(report.getByTestId('alignment-plain')).toContainText(
    'OVERCLAIM: the agent claimed more than the evidence supports',
  );
  await expect(report.getByTestId('phantom-explainer')).toContainText(
    'Phantom Success',
  );
  // The investigation messages mirror the stored state, and only that state.
  const verdictNow = await api<{
    current_verdict: { verdict: string };
    current_alignment: { alignment: string };
  }>(`/executions/${ids.buggy}/verdict`);
  expect(verdictNow.current_alignment.alignment).toBe('OVERCLAIM');
  expect(verdictNow.current_verdict.verdict).toBe('VIOLATION');
  await expect(report.getByTestId('state-message-alignment')).toHaveText(
    'A phantom success has been exposed.',
  );
  await expect(report.getByTestId('state-message-verdict')).toHaveText(
    'The independent witness found a broken outcome.',
  );
  await expect(report.getByText('No phantom detected')).toHaveCount(0);
  await expect(report.getByText('still gathering evidence')).toHaveCount(0);
  // LIVE and laboratory labels are still stated.
  await expect(report.getByTestId('origin-badge')).toHaveText('LIVE');
  await expect(page.getByText('Laboratory fixture.').first()).toBeVisible();
  // Everything the 10-second message needs fits in the first viewport.
  for (const id of [
    'result-headline',
    'reported-status',
    'current-verdict',
    'alignment-plain',
  ]) {
    expect(await startsInViewport(report.getByTestId(id)), id).toBe(true);
  }
  // Facts name the rolled-back write only because the stored invocation says so.
  const rolledBack = evidence.tool_invocations.filter(
    (t) => t.outcome === 'rolled_back',
  );
  expect(rolledBack.length).toBeGreaterThan(0);
  await expect(report.getByTestId('result-facts')).toContainText(
    `attempt ${rolledBack[0].attempt_number} rolled back`,
  );
});

test('collapsed detail is keyboard operable and every record stays inspectable', async () => {
  const report = page.getByTestId('report-buggy');
  const records = report.getByTestId('evidence-records');
  await expect(records).not.toHaveAttribute('open', '');
  const summary = records.locator('summary');
  await summary.focus();
  await page.keyboard.press('Enter');
  await expect(records).toHaveAttribute('open', '');
  await expect(summary).toBeFocused();
  await page.keyboard.press('Space');
  await expect
    .poll(() => records.evaluate((el) => (el as HTMLDetailsElement).open))
    .toBe(false);
  await page.keyboard.press('Enter');
  await expect(records).toHaveAttribute('open', '');
  await expect(records.getByTestId('tool-invocations')).toBeVisible();
  // Every stored record has an Inspect control or a row somewhere on the page.
  await openDetails(report);
  await showCompleteGraph(report);
  await graphSettled(report);
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  const graph = await api<ApiGraph>(`/executions/${ids.buggy}/graph`);
  const all = [
    ...evidence.claims.map((c) => c.id),
    ...evidence.tool_invocations.map((t) => t.id),
    ...evidence.observations.map((o) => o.id),
    ...evidence.findings.map((f) => f.id),
  ];
  for (const id of all) {
    const places = await report
      .locator(`[data-record-id="${id}"], .react-flow__node[data-id="${id}"]`)
      .count();
    expect(places, id).toBeGreaterThan(0);
  }
  // And every graph node is drawn in the complete graph.
  await expect(report.locator('.react-flow__node')).toHaveCount(
    graph.nodes.length,
  );
  // Selecting from a detail section reaches the inspector.
  await records
    .getByRole('button', { name: /^Inspect finding/ })
    .first()
    .click();
  await expect(report.getByTestId('inspector')).toBeFocused();
  await page.keyboard.press('Escape');
  await showCompleteGraph(report); // leave the page in a known state
});

test('key evidence path uses only API nodes and edges; the complete graph and text alternative stay complete', async () => {
  const report = page.getByTestId('report-buggy');
  const toggle = report.getByTestId('graph-scope-toggle');
  const graph = await api<ApiGraph>(`/executions/${ids.buggy}/graph`);
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  // Back to the default (key path).
  await toggle.click();
  await expect(toggle).toHaveAttribute('data-scope', 'key');
  const drawn = report.getByTestId('evidence-graph');
  await expect(drawn).toHaveAttribute('aria-label', /^Key evidence path/);
  // Wait until React Flow has drawn every node and edge the view declares.
  await graphSettled(report);
  await expect(drawn).toContainText('Agent tool call');
  const nodeIds = await drawn
    .locator('.react-flow__node')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-id')!));
  const edgeIds = await drawn
    .locator('.react-flow__edge')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-id')!));
  const apiNodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const apiEdges = new Map(graph.edges.map((e) => [e.id, e]));
  expect(nodeIds.length).toBeLessThan(graph.nodes.length);
  for (const id of nodeIds) expect(apiNodes.has(id), id).toBe(true);
  // Every drawn edge is an API edge between two drawn nodes ...
  for (const id of edgeIds) {
    const e = apiEdges.get(id);
    expect(e, id).toBeTruthy();
    expect(nodeIds).toContain(e!.source);
    expect(nodeIds).toContain(e!.target);
  }
  // ... and every API edge between two drawn nodes is drawn (none dropped).
  const expected = graph.edges
    .filter((e) => nodeIds.includes(e.source) && nodeIds.includes(e.target))
    .map((e) => e.id);
  expect(edgeIds.sort()).toEqual(expected.sort());
  // The key records are all on the path.
  const rolledBack = evidence.tool_invocations.find(
    (t) => t.outcome === 'rolled_back',
  )!;
  const authoritative = evidence.observations.find(
    (o) => o.observation_type === 'authoritative_negative',
  )!;
  for (const id of [
    evidence.claims[0].id,
    rolledBack.id,
    authoritative.id,
    evidence.findings[0].id,
    graph.current.verdict_record_id,
    graph.current.alignment_record_id,
  ]) {
    expect(nodeIds, id).toContain(id);
  }
  // Zoom controls have accessible names.
  const controls = drawn.getByTestId('rf__controls');
  await expect(controls).toHaveAttribute('aria-label', /zoom/i);
  for (const name of [/zoom in/i, /zoom out/i, /fit view/i]) {
    await expect(controls.getByRole('button', { name })).toBeVisible();
  }
  // The complete graph is one click away and matches the API exactly.
  await toggle.click();
  await expect(toggle).toHaveAttribute('data-scope', 'full');
  await graphSettled(report);
  await expect(drawn.locator('.react-flow__node')).toHaveCount(
    graph.nodes.length,
  );
  await expect(drawn.locator('.react-flow__edge')).toHaveCount(
    graph.edges.length,
  );
  // "Graph as text" lists the complete graph even in key-path mode.
  await toggle.click();
  const text = report.locator('details', { hasText: 'Graph as text' });
  // Earlier steps opened every detail section; make sure this one is open.
  await openDetails(report);
  await expect(text).toHaveAttribute('open', '');
  await expect(
    text.getByRole('list', { name: 'Graph nodes' }).getByRole('listitem'),
  ).toHaveCount(graph.nodes.length);
  await expect(
    text
      .getByRole('list', { name: 'Graph relationships' })
      .getByRole('listitem'),
  ).toHaveCount(graph.edges.length);
});

test('timeline: human labels, laboratory-clock note, order-not-causation note, exact times in the row detail', async () => {
  const report = page.getByTestId('report-buggy');
  const timeline = report.getByTestId('timeline');
  const events = await api<ApiEvents>(`/executions/${ids.buggy}/events`);
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  await expect(timeline.locator('> li')).toHaveCount(events.events.length);
  const t = evidence.tool_invocations.find((x) => x.outcome === 'rolled_back')!;
  await expect(timeline).toContainText(
    `Agent called ${t.tool_name} (attempt ${t.attempt_number}) — rolled back`,
  );
  await expect(timeline).toContainText(
    'Independent check: no committed row (authoritative)',
  );
  await expect(report.getByTestId('lab-clock-note')).toContainText(
    'deterministic laboratory clock values, not wall-clock time',
  );
  await expect(report.getByTestId('timeline-note')).toContainText(
    'not causation',
  );
  // The default rows do not print raw timestamps; the row detail does.
  const first = timeline.locator('> li').first();
  await expect(first.locator('.hg-timeline__main')).not.toContainText('2025-');
  const exact = first.getByTestId('timeline-exact');
  await exact.locator('summary').click();
  const e0 = events.events[0];
  await expect(exact).toContainText(e0.logical_time);
  await expect(exact).toContainText(`time_basis ${e0.time_basis}`);
});

test('before/after summary near the top shows the real differences', async () => {
  ids.corrected = await run('corrected');
  const summary = page.getByTestId('before-after-summary');
  await expect(summary).toBeVisible();
  await graphSettled(page.getByTestId('report-corrected'));
  const before = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  const after = await api<ApiEvidence>(`/executions/${ids.corrected}/evidence`);
  await expect(
    summary.getByTestId('summary-buggy').locator('[data-state="VIOLATION"]'),
  ).toHaveCount(1);
  await expect(
    summary.getByTestId('summary-buggy').locator('[data-state="OVERCLAIM"]'),
  ).toHaveCount(1);
  await expect(summary.getByTestId('summary-buggy')).toContainText(
    'attempt 1 rolled back, no retry recorded',
  );
  expect(before.tool_invocations).toHaveLength(1);
  await expect(
    summary.getByTestId('summary-corrected').locator('[data-state="VERIFIED"]'),
  ).toHaveCount(1);
  await expect(
    summary.getByTestId('summary-corrected').locator('[data-state="MATCH"]'),
  ).toHaveCount(1);
  expect(after.tool_invocations.map((x) => x.outcome)).toEqual([
    'rolled_back',
    'committed',
  ]);
  await expect(summary.getByTestId('summary-corrected')).toContainText(
    'attempt 1 rolled back, attempt 2 committed',
  );
  await expect(summary.getByTestId('summary-corrected')).toContainText(
    'Independent check: committed row found',
  );
  // The summary sits above both reports.
  const sBox = (await summary.boundingBox())!;
  const rBox = (await page.getByTestId('report-buggy').boundingBox())!;
  expect(sBox.y).toBeLessThan(rBox.y);
  // After an explicit Compare, existing implementations never read verified_git.
  await page.getByTestId('compare-runs').click();
  await expect(page.getByTestId('fix-retest')).toBeVisible();
  const label = summary.getByTestId('summary-fix-label');
  await expect(label).toContainText('unverified');
  await expect(label).not.toContainText('verified_git');
  await expect(label).toContainText('Comparison of existing implementations');
});

test('stored Git-verified comparison shows verified_git in the summary only because the server says so', async () => {
  await page.goto(`/#/compare/${seed.fix_retest_id}`);
  const label = page.getByTestId('summary-fix-label');
  await expect(label).toBeVisible();
  const stored = await api<{
    fix_case: string;
    fix_evidence_status: string;
    git_confirmed: boolean;
  }>(`/fix-retest/${seed.fix_retest_id}`);
  expect(stored.fix_case).toBe('verified_development_fix');
  expect(stored.fix_evidence_status).toBe('verified_git');
  expect(stored.git_confirmed).toBe(true);
  await expect(label).toContainText('verified_git');
  await expect(page.getByTestId('fix-evidence-status')).toHaveText(
    'verified_git',
  );
  // A Git-verified source change is not, by itself, behavioural proof.
  await expect(page.getByTestId('git-not-behavioural-proof')).toContainText(
    'does not by itself show that the behaviour satisfies every contract',
  );
  // The exposed-phantom framing appears only because the two stored runs say so.
  await expect(page.getByTestId('ba-arc')).toContainText(
    'Exposed phantom, then verified outcome',
  );
});

test('375px: the result is stated near the top of the page', async () => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  await run('buggy');
  const report = page.getByTestId('report-buggy');
  await expect(report.getByTestId('result-headline')).toBeVisible();
  expect(await startsInViewport(report.getByTestId('result-headline'))).toBe(
    true,
  );
  // The result sentence AND the OVERCLAIM explanation are fully inside the
  // first 375x812 viewport (the former 375px limitation, now closed).
  for (const id of [
    'result-headline',
    'state-message-alignment',
    'alignment-plain',
    'phantom-explainer',
  ]) {
    expect(await startsInViewport(report.getByTestId(id)), id).toBe(true);
  }
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    'no horizontal page scroll at 375px',
  ).toBe(true);
});
