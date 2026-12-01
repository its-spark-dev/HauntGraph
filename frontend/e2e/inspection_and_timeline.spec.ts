/**
 * Task 16.4: evidence inspection and the Capture_Timestamp timeline, in a real
 * browser against the REAL backend. Nothing is mocked. Expected values are read
 * from the API by the test itself and compared with what the page shows.
 *
 * NOT covered here, and why: late captures, untrusted timestamps and superseded
 * observations are not produced by the real Fault_Lab scenario, so their
 * flagging is tested in src/investigation/inspection.test.tsx with stored-shape
 * responses. A missing record cannot be produced by the real backend either
 * (every id the page offers resolves); that state is also a unit test.
 */
import { expect, test, type Page } from '@playwright/test';
import { openDetails, showCompleteGraph } from './support/ui';

const backend = `http://localhost:${process.env.E2E_BACKEND_PORT ?? '8765'}`;

interface ApiEvent {
  record_id: string;
  kind: string;
  logical_time: string;
  time_basis: string;
  ingestion_seq: number | null;
}
interface ApiEvents {
  events: ApiEvent[];
  as_of?: { seq: number } | null;
}
interface ApiEvidence {
  observations: {
    id: string;
    classification: string;
    observation_type: string;
    capture_ts: string;
    ingestion_seq: number;
    provenance: Record<string, unknown>;
  }[];
  findings: {
    id: string;
    classification: string;
    condition_id: string | null;
    observation_ids: string[];
  }[];
}

test.describe.configure({ mode: 'serial' });

let page: Page;
let executionId = '';
/** Read once in beforeAll. */
let EVENTS: ApiEvents;
let EVENTS_AS_OF: ApiEvents;
let EVIDENCE: ApiEvidence;
const AS_OF_SEQ = 3;

async function api<T>(path: string): Promise<T> {
  const r = await page.request.get(`${backend}${path}`);
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
}

/** The ULID part of a prefixed record id (`obs_<ULID>`). */
const ulid = (id: string) => id.slice(id.indexOf('_') + 1);

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  await page.goto('/');
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === 'POST' &&
      /\/scenarios\/[^/]+\/run$/.test(r.url()),
  );
  await page.getByTestId('run-buggy').click();
  executionId = ((await (await response).json()) as { execution_id: string })
    .execution_id;
  const report = page.getByTestId('report-buggy');
  await expect(report).toBeVisible();
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
  await expect(report.getByTestId('timeline')).toBeVisible();
  EVENTS = await api<ApiEvents>(`/executions/${executionId}/events`);
  EVENTS_AS_OF = await api<ApiEvents>(
    `/executions/${executionId}/events?as_of_seq=${AS_OF_SEQ}`,
  );
  EVIDENCE = await api<ApiEvidence>(`/executions/${executionId}/evidence`);
});

test.afterAll(async () => {
  await page.context().close();
});

const report = () => page.getByTestId('report-buggy');
const timelineIds = () =>
  report()
    .getByTestId('timeline')
    .locator('> li')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-record-id')));

test.describe('timeline', () => {
  test('rows are in the exact order GET /events returned, ascending by logical time then ULID', async () => {
    const data = EVENTS;
    expect(data.events.length).toBeGreaterThan(5);
    expect(await timelineIds()).toEqual(data.events.map((e) => e.record_id));
    // The order is ascending by logical time, ties broken by ULID.
    for (let i = 1; i < data.events.length; i++) {
      const a = data.events[i - 1];
      const b = data.events[i];
      const ta = Date.parse(a.logical_time);
      const tb = Date.parse(b.logical_time);
      expect(tb).toBeGreaterThanOrEqual(ta);
      if (ta === tb) expect(ulid(b.record_id) >= ulid(a.record_id)).toBe(true);
    }
    // Captured observations are placed by capture_ts and say so.
    const obsRow = report().locator(
      `[data-testid="timeline"] > li[data-record-id^="obs_"]`,
    );
    for (const text of await obsRow.allTextContents()) {
      expect(text).toContain('captured (capture_ts)');
    }
  });

  test('derived records are labeled with the time field they really use', async () => {
    const data = EVENTS;
    const expected: Record<string, string> = {
      capture_ts: 'captured (capture_ts)',
      evaluation_time: 'evaluated (evaluation_time)',
      recorded_at: 'recorded (recorded_at)',
      created_at: 'created (created_at)',
    };
    for (const e of data.events) {
      await expect(
        report().locator(
          `[data-testid="timeline"] > li[data-record-id="${e.record_id}"]`,
        ),
      ).toContainText(expected[e.time_basis]);
    }
    expect(data.events.some((e) => e.kind === 'verdict')).toBe(true);
  });

  test('an as-of view is read-only, matches GET /events?as_of_seq=N, and can be left', async () => {
    const seq = AS_OF_SEQ;
    const data = EVENTS_AS_OF;
    const form = report().getByTestId('as-of-form');
    await form
      .getByLabel(/Show timeline as of ingestion_seq/)
      .fill(String(seq));
    await form
      .getByRole('button', { name: 'Show historical timeline' })
      .click();
    await expect(report().getByTestId('as-of-note')).toContainText(
      `at or before ${seq}`,
    );
    await expect.poll(timelineIds).toEqual(data.events.map((e) => e.record_id));
    await form
      .getByRole('button', { name: 'Back to current timeline' })
      .click();
    const current = EVENTS;
    await expect
      .poll(timelineIds)
      .toEqual(current.events.map((e) => e.record_id));
    await expect(report().getByTestId('as-of-note')).toHaveCount(0);
    // Bad input is rejected in the page, not sent.
    await form.getByLabel(/Show timeline as of/).fill('-2');
    await form
      .getByRole('button', { name: 'Show historical timeline' })
      .click();
    await expect(form.getByRole('alert')).toBeVisible();
    await form.getByLabel(/Show timeline as of/).fill('');
  });
});

test.describe('inspection', () => {
  test('selecting a Finding shows its observations and condition with classification labels adjacent', async () => {
    const ev = EVIDENCE;
    const finding = ev.findings.find((f) => f.observation_ids.length > 0)!;
    expect(finding, 'a finding that cites observations').toBeTruthy();
    await openDetails(report());
    const button = report()
      .locator(`[data-testid="finding"][data-record-id="${finding.id}"]`)
      .getByRole('button', { name: /Inspect finding/ });
    await button.click();
    const inspector = report().getByTestId('inspector');
    await expect(inspector.getByTestId('inspector-record')).toHaveAttribute(
      'data-record-id',
      finding.id,
    );
    // Every referenced observation is shown, with its classification label in
    // the same header row (adjacent), matching what the API stores.
    const cards = inspector.getByTestId('inspector-observation');
    await expect(cards).toHaveCount(finding.observation_ids.length);
    for (const id of finding.observation_ids) {
      const o = ev.observations.find((x) => x.id === id)!;
      const card = inspector.locator(
        `[data-testid="inspector-observation"][data-record-id="${id}"]`,
      );
      const head = card.getByTestId('inspector-evidence-head');
      const classText = o.classification.replace(/_/g, ' ');
      await expect(head).toContainText(new RegExp(classText, 'i'));
      await expect(
        head.locator('[data-domain="classification"]'),
      ).toHaveAttribute('data-state', o.classification);
      await expect(card).toContainText(o.capture_ts);
      await expect(card).toContainText(`Ingestion sequence`);
      await expect(card).toContainText(o.observation_type);
      // Provenance in words, with the verified flag.
      const words = card.getByTestId('provenance-words');
      await expect(words).toContainText('Producer');
      await expect(words).toContainText('Source of truth');
      await expect(words).toContainText('Snapshot');
      await expect(words).toContainText('Condition binding');
      await expect(words).toContainText(
        o.provenance.verified === true ? 'verified: true' : 'verified: false',
      );
    }
    // The finding's own classification label is beside it, and its condition shows.
    await expect(
      inspector
        .getByTestId('inspector-record')
        .getByTestId('inspector-evidence-head')
        .first()
        .locator('[data-domain="classification"]'),
    ).toHaveAttribute('data-state', finding.classification);
    if (finding.condition_id) {
      await expect(
        inspector.locator(
          `[data-testid="inspector-condition"][data-record-id="${finding.condition_id}"]`,
        ),
      ).toBeVisible();
    }
  });

  test('the API provenance has no verification material, and the inspector shows none', async () => {
    const ev = EVIDENCE;
    for (const o of ev.observations) {
      expect(Object.keys(o.provenance).sort()).toEqual([
        'condition_binding',
        'producer_id',
        'snapshot_id',
        'source_of_truth_id',
        'verified',
      ]);
    }
    const text = (await report().getByTestId('inspector').textContent()) ?? '';
    expect(text).not.toMatch(/\b(hmac|mac|secret|signing|key)\b/i);
    expect(text).not.toMatch(/"(mac|hmac|key|secret|signature)"/i);
  });

  test('selection moves focus to the inspector and Escape returns it to the control', async () => {
    const ev = EVIDENCE;
    const obsId = ev.observations[0].id;
    const row = report()
      .locator(`[data-testid="timeline"] > li[data-record-id="${obsId}"]`)
      .getByRole('button')
      .first();
    await row.focus();
    await page.keyboard.press('Enter');
    const inspector = report().getByTestId('inspector');
    await expect(inspector).toBeFocused();
    await expect(inspector.getByTestId('inspector-record')).toHaveAttribute(
      'data-record-id',
      obsId,
    );
    await page.keyboard.press('Escape');
    await expect(row).toBeFocused();
    // Same for Space, and for the Back button.
    await row.focus();
    await page.keyboard.press('Space');
    await expect(inspector).toBeFocused();
    await inspector.getByTestId('inspector-return').click();
    await expect(row).toBeFocused();
  });

  test('one selection is shown on the timeline, graph, lists and inspector by record id', async () => {
    const ev = EVIDENCE;
    const obsId = ev.observations[ev.observations.length - 1].id;
    // Any stored record can be selected from the complete graph; the default
    // key path only draws the records the finding rests on.
    await showCompleteGraph(report());
    await openDetails(report());
    const marked = async (id: string) =>
      report()
        .locator(`[aria-current="true"]`)
        .evaluateAll(
          (els, want) =>
            els
              .map(
                (e) =>
                  e.getAttribute('data-record-id') ?? e.getAttribute('data-id'),
              )
              .filter((v) => v === want).length,
          id,
        );
    // Select from the timeline.
    await report()
      .locator(`[data-testid="timeline"] > li[data-record-id="${obsId}"]`)
      .getByRole('button')
      .first()
      .click();
    await expect(report().getByTestId('inspector-record')).toHaveAttribute(
      'data-record-id',
      obsId,
    );
    await expect(
      report().locator(
        `[data-testid="timeline"] > li[data-record-id="${obsId}"]`,
      ),
    ).toHaveAttribute('aria-current', 'true');
    await expect(
      report().locator(
        `[data-testid="observation"][data-record-id="${obsId}"]`,
      ),
    ).toHaveAttribute('aria-current', 'true');
    await expect(
      report().locator(`.react-flow__node[data-id="${obsId}"]`),
    ).toHaveAttribute('aria-current', 'true');
    expect(await marked(obsId)).toBeGreaterThanOrEqual(3);
    // Exactly one record is current in the timeline.
    await expect(
      report().locator('[data-testid="timeline"] > li[aria-current="true"]'),
    ).toHaveCount(1);

    // Select a different record from the graph; every view follows.
    const other = ev.observations[0].id;
    expect(other).not.toBe(obsId);
    const node = report().locator(`.react-flow__node[data-id="${other}"]`);
    // Focus the node only once it is laid out (React Flow hides a node until it
    // is measured, and a hidden element cannot take focus), and confirm focus
    // really arrived before pressing Enter.
    await expect(node).toBeVisible();
    await node.focus();
    await expect(node).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(report().getByTestId('inspector')).toBeFocused();
    await expect(report().getByTestId('inspector-record')).toHaveAttribute(
      'data-record-id',
      other,
    );
    await expect(
      report().locator(
        `[data-testid="timeline"] > li[data-record-id="${other}"]`,
      ),
    ).toHaveAttribute('aria-current', 'true');
    await expect(
      report().locator(`[data-testid="timeline"] > li[aria-current="true"]`),
    ).toHaveCount(1);
    await expect(
      report().locator(`.react-flow__node[data-id="${obsId}"]`),
    ).not.toHaveAttribute('aria-current', 'true');
    // Escape goes back to the graph node that was used.
    await page.keyboard.press('Escape');
    await expect(node).toBeFocused();

    // Select from the Spectral_View backing list.
    const spectralRow = report().locator(
      `[data-testid="spectral-record"][data-record-id="${obsId}"]`,
    );
    await expect(spectralRow).toHaveCount(1);
    {
      await spectralRow
        .getByRole('button', { name: /^Inspect observation/ })
        .click();
      await expect(spectralRow).toHaveAttribute('aria-current', 'true');
      await expect(report().getByTestId('inspector-record')).toHaveAttribute(
        'data-record-id',
        obsId,
      );
      await expect(
        report().locator(
          `[data-testid="timeline"] > li[data-record-id="${obsId}"]`,
        ),
      ).toHaveAttribute('aria-current', 'true');
    }
  });

  test('verdict, alignment, claim and tool records say what kind of evidence they are', async () => {
    const data = EVENTS;
    const wants: [string, RegExp][] = [
      ['claim', /Untrusted self-report/],
      ['tool_invocation', /Agent-side event/],
      ['observation', /Independent observation/],
      ['finding', /Derived/],
      ['verdict', /Derived/],
      ['alignment', /Derived/],
    ];
    for (const [kind, re] of wants) {
      const e = data.events.find((x) => x.kind === kind)!;
      await report()
        .locator(
          `[data-testid="timeline"] > li[data-record-id="${e.record_id}"]`,
        )
        .getByRole('button')
        .first()
        .click();
      await expect(report().getByTestId('inspector-trust')).toContainText(re);
      await expect(report().getByTestId('inspector-record')).toHaveAttribute(
        'data-record-id',
        e.record_id,
      );
    }
  });
});
