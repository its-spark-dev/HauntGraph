/**
 * Task 16.3: the Spectral_View in a real browser against the REAL backend.
 * Nothing is mocked. Expected values are read from the API by the test itself
 * (GET /verdict, /evidence, /graph) and compared with what the page shows.
 *
 * Covered against the real backend:
 *   - OVERCLAIM (buggy run): evidence-backed mismatch, backing records revealed
 *   - MATCH (corrected run): "No verified mismatch", nothing highlighted
 *
 * NOT covered here, and why: NOT_ASSESSABLE and UNDERCLAIM have no real path.
 * The Fault_Lab scenario only produces the two runs above, and the API offers no
 * way to create an execution without a claim or with an open window. Those two
 * presentations are tested in src/investigation/spectral/spectral.test.tsx with
 * stored-shape responses, and the distinctness of all three is checked there.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;

interface ApiGraph {
  nodes: { id: string; kind: string }[];
  edges: { id: string; source: string; target: string; relation: string }[];
}
interface ApiEvidence {
  claims: { id: string }[];
  tool_invocations: { id: string; outcome: string }[];
  observations: { id: string; observation_type: string }[];
  findings: { id: string }[];
}
interface ApiVerdict {
  current_verdict: { id: string; verdict: string } | null;
  current_alignment: { id: string; alignment: string } | null;
  evaluation_history: { id: string; is_current: boolean }[];
}

// Room for one real Retry-After wait (the api() helper below).
test.describe.configure({ mode: 'serial', timeout: 150_000 });
let page: Page;
const ids = { buggy: '', corrected: '' };

/** Press a button; wait out a real 429 from the demo limiter and press again. */
async function runScenario(kind: 'buggy' | 'corrected'): Promise<string> {
  for (let attempt = 0; ; attempt++) {
    const response = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' &&
        /\/scenarios\/[^/]+\/run$/.test(r.url()),
    );
    await page.getByTestId(`run-${kind}`).click();
    const r = await response;
    if (r.status() !== 429 || attempt >= 2) {
      return ((await r.json()) as { execution_id: string }).execution_id;
    }
    await page.waitForTimeout(
      (Number(r.headers()['retry-after'] ?? '60') + 1) * 1000,
    );
  }
}
async function api<T>(path: string): Promise<T> {
  // The backend's real read limit is shared with the browser and with earlier
  // spec files; wait out a real 429's Retry-After rather than fail on pacing.
  let r = await page.request.get(`${backend}${path}`);
  for (let attempt = 0; r.status() === 429 && attempt < 2; attempt++) {
    await page.waitForTimeout(
      (Number(r.headers()['retry-after'] ?? '60') + 1) * 1000,
    );
    r = await page.request.get(`${backend}${path}`);
  }
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
}
/** React Flow draws edges after measuring; wait until all declared ones exist. */
async function graphSettled(report: Locator) {
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  return graph;
}
const recordIds = (spectral: Locator) =>
  spectral
    .getByTestId('spectral-record')
    .evaluateAll((els) =>
      els.map((e) => e.getAttribute('data-record-id') ?? ''),
    );

test.beforeAll(async ({ browser }) => {
  test.setTimeout(200_000);
  page = await (await browser.newContext()).newPage();
  await page.goto('/');
  ids.buggy = await runScenario('buggy');
  await expect(page.getByTestId('report-buggy')).toBeVisible();
  ids.corrected = await runScenario('corrected');
  await expect(page.getByTestId('report-corrected')).toBeVisible();
  await graphSettled(page.getByTestId('report-buggy'));
  await graphSettled(page.getByTestId('report-corrected'));
});
test.afterAll(async () => {
  await page.context().close();
});

test('OVERCLAIM: an evidence-backed mismatch whose every record is a stored one', async () => {
  const report = page.getByTestId('report-buggy');
  const spectral = report.getByTestId('spectral-reveal');
  const verdict = await api<ApiVerdict>(`/executions/${ids.buggy}/verdict`);
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  const graph = await api<ApiGraph>(`/executions/${ids.buggy}/graph`);
  expect(verdict.current_alignment?.alignment).toBe('OVERCLAIM');

  await expect(spectral).toHaveAttribute('data-presentation', 'mismatch');
  await expect(spectral).toHaveAttribute('data-alignment', 'OVERCLAIM');
  await expect(spectral.getByTestId('spectral-headline')).toHaveText(
    'Evidence-backed mismatch: OVERCLAIM',
  );
  // Reported claim vs independent outcome, side by side in the lens.
  await expect(spectral.getByTestId('spectral-claimed')).toHaveText(
    'Claimed SUCCESS',
  );
  await expect(spectral.getByTestId('spectral-verdict')).toHaveText(
    'VIOLATION',
  );
  await expect(spectral.getByTestId('spectral-claim-layer')).toContainText(
    'Self-reported · unverified',
  );
  await expect(spectral.getByTestId('spectral-reality-layer')).toContainText(
    'Independently verified',
  );
  // The failing condition is outlined AND named in text.
  const failing = spectral.getByTestId('unmet-condition');
  await expect(failing).toHaveCount(1);
  await expect(failing).toHaveAttribute('data-spectral', 'highlight');
  await expect(failing).toContainText('Mismatch condition');

  // Every backing record resolves to a stored API record by id.
  const shown = await recordIds(spectral);
  const stored = new Set([
    ...evidence.claims.map((c) => c.id),
    ...evidence.tool_invocations.map((t) => t.id),
    ...evidence.observations.map((o) => o.id),
    ...evidence.findings.map((f) => f.id),
    verdict.current_verdict!.id,
    verdict.current_alignment!.id,
  ]);
  expect(shown.length).toBeGreaterThanOrEqual(6);
  for (const id of shown) expect(stored.has(id), id).toBe(true);
  // The records the story needs are all there.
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
    verdict.current_verdict!.id,
    verdict.current_alignment!.id,
  ]) {
    expect(shown, id).toContain(id);
  }
  await expect(
    spectral.locator(`[data-record-id="${rolledBack.id}"]`),
  ).toContainText('Rolled back');
  await expect(
    spectral.locator(`[data-record-id="${authoritative.id}"]`),
  ).toHaveAttribute('data-spectral-role', 'contradicts');
  await expect(
    spectral.locator(`[data-record-id="${verdict.current_verdict!.id}"]`),
  ).toHaveAttribute('data-current', 'true');

  // Relationships are exactly stored graph edges.
  const edgeIds = await spectral
    .getByTestId('spectral-relation')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-edge-id')));
  expect(edgeIds.length).toBeGreaterThan(3);
  const apiEdges = new Set(graph.edges.map((e) => e.id));
  for (const id of edgeIds)
    expect(apiEdges.has(id ?? ''), String(id)).toBe(true);
  expect(edgeIds.join()).toContain('cites');
  expect(edgeIds.join()).toContain('concerns');
});

test('OVERCLAIM: the same nodes and edges are marked in the evidence graph, in text as well as outline', async () => {
  const report = page.getByTestId('report-buggy');
  const graph = report.getByTestId('evidence-graph');
  const apiGraph = await api<ApiGraph>(`/executions/${ids.buggy}/graph`);
  const nodes = graph.locator('.react-flow__node.spx-node-hl');
  const marked = await nodes.evaluateAll((els) =>
    els.map((e) => e.getAttribute('data-id') ?? ''),
  );
  expect(marked.length).toBeGreaterThan(5);
  const apiNodes = new Set(apiGraph.nodes.map((n) => n.id));
  for (const id of marked) expect(apiNodes.has(id), id).toBe(true);
  // Text marker inside every highlighted node (not colour alone).
  for (const id of marked) {
    await expect(
      graph.locator(`.react-flow__node[data-id="${id}"]`),
    ).toContainText('Spectral_View: backs the mismatch');
  }
  // The highlighted nodes are exactly the lens's records plus conditions/execution.
  const shown = await recordIds(report.getByTestId('spectral-reveal'));
  for (const id of shown) expect(marked, id).toContain(id);
  const edgeIds = await graph
    .locator('.react-flow__edge.spx-edge-hl')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-id') ?? ''));
  expect(edgeIds.length).toBeGreaterThan(3);
  const apiEdgeIds = new Set(apiGraph.edges.map((e) => e.id));
  for (const id of edgeIds) expect(apiEdgeIds.has(id), id).toBe(true);
  // Outline is a thick double line, a non-colour cue.
  const outline = await nodes
    .first()
    .evaluate((e) => getComputedStyle(e).outlineStyle);
  expect(outline).toBe('double');
});

test('OVERCLAIM: hiding the lens removes the highlight; revealing restores it', async () => {
  const report = page.getByTestId('report-buggy');
  const spectral = report.getByTestId('spectral-reveal');
  const toggle = spectral.getByRole('button', { name: 'Reveal Spectral_View' });
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(spectral.getByTestId('spectral-lens')).toHaveCount(0);
  // The alignment is still stated in text.
  await expect(spectral.getByTestId('alignment-text')).toHaveText('OVERCLAIM');
  const graph = await graphSettled(report);
  await expect(graph.locator('.spx-node-hl')).toHaveCount(0);
  await expect(graph.locator('.spx-edge-hl')).toHaveCount(0);
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await graphSettled(report);
  await expect(graph.locator('.spx-node-hl').first()).toBeVisible();
});

test('OVERCLAIM: every revealed record is keyboard-operable and opens its stored record', async () => {
  const report = page.getByTestId('report-buggy');
  const spectral = report.getByTestId('spectral-reveal');
  const evidence = await api<ApiEvidence>(`/executions/${ids.buggy}/evidence`);
  await graphSettled(report);
  const records = spectral.getByTestId('spectral-record');
  const count = await records.count();
  expect(count).toBeGreaterThanOrEqual(6);
  for (let i = 0; i < count; i++) {
    const rec = records.nth(i);
    const id = (await rec.getAttribute('data-record-id'))!;
    const button = rec.getByRole('button', { name: /^Inspect/ });
    // The button has an accessible name and is a Tab stop.
    await expect(button).toHaveAccessibleName(/^Inspect .+ \w{6}$/);
    await button.focus();
    await expect(button).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(report.getByTestId('inspector-json')).toContainText(
      `"id": "${id}"`,
    );
    await expect(spectral.getByTestId('spectral-selected')).toContainText(id);
  }
  // Tab reaches the next control from the last record without trapping focus.
  await page.keyboard.press('Tab');
  expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe(
    'BODY',
  );
  expect(evidence.observations.length).toBeGreaterThan(0);
});

test('MATCH: "No verified mismatch" and no contradiction highlighted anywhere', async () => {
  const report = page.getByTestId('report-corrected');
  const spectral = report.getByTestId('spectral-reveal');
  const verdict = await api<ApiVerdict>(`/executions/${ids.corrected}/verdict`);
  const evidence = await api<ApiEvidence>(
    `/executions/${ids.corrected}/evidence`,
  );
  expect(verdict.current_alignment?.alignment).toBe('MATCH');
  await expect(spectral).toHaveAttribute('data-presentation', 'no-mismatch');
  await expect(spectral.getByTestId('spectral-headline')).toHaveText(
    'No verified mismatch',
  );
  await expect(spectral.getByTestId('spectral-claimed')).toHaveText(
    'Claimed SUCCESS',
  );
  await expect(spectral.getByTestId('spectral-verdict')).toHaveText('VERIFIED');
  await expect(spectral.getByText(/Evidence-backed mismatch/)).toHaveCount(0);
  await expect(spectral.locator('[data-spectral="highlight"]')).toHaveCount(0);
  await expect(spectral.locator('.hg-fx-highlight')).toHaveCount(0);
  await expect(spectral.locator('.hg-fx-phantom')).toHaveCount(0);
  const graph = await graphSettled(report);
  await expect(graph.locator('.spx-node-hl')).toHaveCount(0);
  await expect(graph.locator('.spx-edge-hl')).toHaveCount(0);
  // It still reveals the stored records the agreement rests on, including the
  // rolled-back first attempt and the committed retry.
  const shown = await recordIds(spectral);
  for (const t of evidence.tool_invocations) expect(shown).toContain(t.id);
  for (const o of evidence.observations) expect(shown).toContain(o.id);
  expect(evidence.tool_invocations.map((t) => t.outcome)).toEqual(
    expect.arrayContaining(['rolled_back', 'committed']),
  );
  const current = spectral.locator(
    `[data-record-id="${verdict.current_alignment!.id}"]`,
  );
  await expect(current).toHaveAttribute('data-current', 'true');
});

test('the presentations differ in text, glyph and border pattern, not only colour', async () => {
  const read = (id: string) =>
    page
      .getByTestId(id)
      .getByTestId('spectral-reveal')
      .evaluate((root) => {
        const banner = root.querySelector('[data-testid="spectral-banner"]')!;
        return {
          title: banner.querySelector('h4')!.textContent,
          glyph: banner.querySelector('svg')!.innerHTML,
          rootBorder: getComputedStyle(root).borderStyle,
          bannerBorder: getComputedStyle(banner).borderWidth,
          claimBorder: getComputedStyle(
            root.querySelector('[data-testid="spectral-claim-layer"]')!,
          ).borderStyle,
        };
      });
  const over = await read('report-buggy');
  const match = await read('report-corrected');
  expect(over.title).not.toBe(match.title);
  expect(over.glyph).not.toBe(match.glyph);
  expect(over.rootBorder).toBe('dashed');
  expect(match.rootBorder).toBe('solid');
  // The claim is a dashed ghost on a mismatch and a plain solid card on a match.
  expect(over.claimBorder).toBe('dashed');
  expect(match.claimBorder).toBe('solid');
});

test('narrow screen: the lens stacks and the page does not scroll sideways', async () => {
  await page.setViewportSize({ width: 375, height: 800 });
  // Layout settles after the live resize (the graph re-fits itself).
  await expect
    .poll(
      () =>
        page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        ),
      { message: 'horizontal page overflow in px' },
    )
    .toBeLessThanOrEqual(1);
  const wide = await page.evaluate(() =>
    [...document.querySelectorAll('.spx, .spx *')]
      .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1)
      .slice(0, 5)
      .map((el) => `${el.tagName}.${el.className}`),
  );
  expect(wide).toEqual([]);
  const cols = await page
    .getByTestId('report-buggy')
    .locator('.spx__stage')
    .evaluate((e) => getComputedStyle(e).gridTemplateColumns.split(' ').length);
  expect(cols).toBe(1);
  await page.setViewportSize({ width: 1280, height: 720 });
});
