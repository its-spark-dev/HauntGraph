/**
 * Task 18.2: the three-minute demo arc in a real browser against the REAL backend.
 * Nothing is mocked.
 *
 * The data is the real Wave 17 repair, rebuilt from Git history by
 * scripts/demo_arc.py (see playwright.config.ts) into a temporary database:
 *   BEFORE  the source at commit 833f198, re-executed today with that commit's own
 *           backend code (a temporary git worktree), reported SUCCESS, VIOLATION;
 *   REPAIR  the Kiro-edited source at commit 3f6643e (byte-identical at HEAD);
 *   AFTER   the repaired source re-executed with the checked-out code: VERIFIED.
 * The server re-verifies the Git proof every time the comparison is read.
 *
 * What is LIVE here: the page reads a running backend. What is RECORDED: the Kiro IDE
 * investigation and source edit (Wave 17, KIRO_USAGE.md); this test never claims to
 * replay them. The MCP beat is a PROTOCOL test over real stdio JSON-RPC, distinct from
 * that recorded Kiro IDE interaction.
 */
import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { expect, test, type Page } from '@playwright/test';
import { openDetails } from './support/ui';
import { lazyJson } from './support/lazyJson';

interface ArcRun {
  execution_id: string;
  verdict: string;
  verdict_id: string;
  alignment: string;
  alignment_id: string;
  claim_ids: string[];
  finding_ids: string[];
  tool_invocations: { id: string; attempt_number: number; outcome: string }[];
  observations: { id: string; observation_type: string }[];
  manifest_id: string;
  source_digest: string;
  change_reference: string;
  end_ts: string | null;
  clock_backing: string;
}
interface Arc {
  head_commit: string;
  commits: { before: string; repair: string; after_head: string };
  digests: { before: string; after: string };
  before: ArcRun;
  after: ArcRun;
  repair: { fix_retest_id: string };
  control: { fix_retest_id: string };
  timings: { total_setup_s: number };
}
interface ApiComparison {
  fix_retest_id: string;
  fix_case: string;
  fix_evidence_status: string;
  git_confirmed: boolean;
  retest_outcome: string;
  equivalence_ok: boolean;
  equivalence: { field_details: { field: string; matches: boolean }[] };
}

const arc = lazyJson<Arc>('E2E_ARC_FILE');
const backend = process.env.E2E_ARC_BACKEND ?? '';
const frontend = process.env.E2E_ARC_FRONTEND ?? '';
const repoRoot = process.env.E2E_REPO_ROOT ?? '';
const python =
  process.env.E2E_PYTHON ?? join(repoRoot, 'backend/.venv/bin/python');
const arcDb = join(process.env.E2E_DB_DIR ?? '', 'demo-arc.sqlite3');
const BUDGET_MS = 180_000;

test.use({ baseURL: frontend });
test.describe.configure({ mode: 'serial' });
let page: Page;
let walkStart = 0;
const beats: { beat: string; ms: number }[] = [];

const api = async <T>(path: string): Promise<T> => {
  const r = await page.request.get(`${backend}${path}`);
  expect(r.ok(), path).toBe(true);
  return (await r.json()) as T;
};
/** Run one beat and record how long it took. */
async function beat(name: string, body: () => Promise<void>) {
  const t = Date.now();
  await body();
  beats.push({ beat: name, ms: Date.now() - t });
}
const before = () => page.getByTestId('report-before');
const after = () => page.getByTestId('report-after');
async function settled(report: ReturnType<typeof before>) {
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
}

test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext()).newPage();
  walkStart = Date.now();
});
test.afterAll(async () => {
  await page.context().close();
});

test('beat 1-2: the agent reports SUCCESS; the independent verdict beside it is VIOLATION', async () => {
  await beat('1-2 reported success vs verdict', async () => {
    // The stored comparison is the arc's entry point (GET only).
    await page.goto(`/#/compare/${arc.repair.fix_retest_id}`);
    await expect(page.getByTestId('compare-stored')).toBeVisible();
    await expect(before()).toBeVisible();
    await expect(after()).toBeVisible();
    await settled(before());
    const verdict = await api<{
      current_verdict: { id: string; verdict: string };
      current_alignment: { id: string; alignment: string };
    }>(`/executions/${arc.before.execution_id}/verdict`);
    expect(verdict.current_verdict.verdict).toBe('VIOLATION');
    expect(verdict.current_verdict.id).toBe(arc.before.verdict_id);
    expect(verdict.current_alignment.alignment).toBe('OVERCLAIM');
    await expect(before().getByTestId('reported-status')).toContainText(
      /success/i,
    );
    await expect(before().getByTestId('current-verdict')).toContainText(
      'VIOLATION',
    );
    // Everything on this page is opened from storage.
    await expect(
      page.getByTestId('origin-badge').filter({ hasText: 'LIVE' }),
    ).toHaveCount(0);
    await expect(before().getByTestId('origin-badge')).toHaveText('RECORDED');
  });
});

test('beat 3: the rolled-back write and the authoritative-negative observation', async () => {
  await beat('3 rollback + independent observation', async () => {
    const rolledBack = arc.before.tool_invocations.filter(
      (t) => t.outcome === 'rolled_back',
    );
    expect(rolledBack).toHaveLength(1);
    expect(arc.before.tool_invocations.map((t) => t.outcome)).not.toContain(
      'committed',
    );
    // Tool calls and observation cards are collapsed detail by default.
    await openDetails(before());
    const table = before().getByTestId('tool-invocations');
    await expect(table).toContainText('Rolled back');
    await expect(table).not.toContainText('Committed');
    const auth = arc.before.observations.find(
      (o) => o.observation_type === 'authoritative_negative',
    )!;
    expect(auth).toBeTruthy();
    const obs = before().locator(
      `[data-testid="observation"][data-record-id="${auth.id}"]`,
    );
    await expect(obs).toBeVisible();
    await expect(obs).toContainText(/authoritative/i);
  });
});

test('beat 4: Spectral_View shows the OVERCLAIM with every backing record by stored id', async () => {
  await beat('4 Spectral OVERCLAIM', async () => {
    const spectral = before().getByTestId('spectral-reveal');
    await expect(spectral).toHaveAttribute('data-presentation', 'mismatch');
    await expect(spectral).toHaveAttribute('data-alignment', 'OVERCLAIM');
    await expect(spectral.getByTestId('spectral-headline')).toHaveText(
      'Evidence-backed mismatch: OVERCLAIM',
    );
    await expect(spectral.getByTestId('spectral-claimed')).toHaveText(
      'Claimed SUCCESS',
    );
    await expect(spectral.getByTestId('spectral-verdict')).toHaveText(
      'VIOLATION',
    );
    const shown = await spectral
      .getByTestId('spectral-record')
      .evaluateAll((els) =>
        els.map((e) => e.getAttribute('data-record-id') ?? ''),
      );
    const rolledBack = arc.before.tool_invocations.find(
      (t) => t.outcome === 'rolled_back',
    )!;
    const auth = arc.before.observations.find(
      (o) => o.observation_type === 'authoritative_negative',
    )!;
    for (const id of [
      arc.before.claim_ids[0],
      rolledBack.id,
      auth.id,
      arc.before.finding_ids[0],
      arc.before.verdict_id,
      arc.before.alignment_id,
    ]) {
      expect(shown, id).toContain(id);
    }
  });
});

test('beat 5: inspecting the finding opens its backing observation and condition', async () => {
  await beat('5 inspectable proof', async () => {
    const findingId = arc.before.finding_ids[0];
    await before()
      .locator(`[data-testid="finding"][data-record-id="${findingId}"]`)
      .getByRole('button', { name: /Inspect finding/ })
      .click();
    const inspector = before().getByTestId('inspector');
    await expect(inspector.getByTestId('inspector-record')).toHaveAttribute(
      'data-record-id',
      findingId,
    );
    const evidence = await api<{
      findings: { id: string; observation_ids: string[] }[];
    }>(`/executions/${arc.before.execution_id}/evidence`);
    const finding = evidence.findings.find((f) => f.id === findingId)!;
    expect(finding.observation_ids.length).toBeGreaterThan(0);
    await expect(inspector.getByTestId('inspector-observation')).toHaveCount(
      finding.observation_ids.length,
    );
    await expect(inspector.getByTestId('inspector-condition')).toBeVisible();
  });
});

test('beat 6-7: repair comparison, VIOLATION to VERIFIED, with the Git-verified development repair', async () => {
  await beat('6-7 fix and retest', async () => {
    const api1 = await api<ApiComparison>(
      `/fix-retest/${arc.repair.fix_retest_id}`,
    );
    expect(api1.fix_case).toBe('verified_development_fix');
    expect(api1.fix_evidence_status).toBe('verified_git');
    expect(api1.git_confirmed).toBe(true);
    expect(api1.retest_outcome).toBe('VERIFIED');
    expect(api1.equivalence_ok).toBe(true);
    const view = page.getByTestId('fix-retest');
    await expect(view.getByTestId('fix-case-heading')).toHaveText(
      'Git-verified development repair',
    );
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'verified_git',
    );
    await expect(view.getByTestId('git-confirmed')).toContainText('Yes');
    await expect(view.getByTestId('equivalence-ok')).toContainText('Yes');
    await expect(view.getByTestId('side-before')).toContainText(/violation/i);
    await expect(view.getByTestId('side-after')).toContainText(/verified/i);
    await expect(view.getByTestId('side-after')).toContainText(/match/i);
    // Manifest equivalence: every field matches, one row per server field.
    const rows = view.getByTestId('equivalence-table').locator('tbody tr');
    await expect(rows).toHaveCount(api1.equivalence.field_details.length);
    for (const f of api1.equivalence.field_details) {
      expect(f.matches, f.field).toBe(true);
      await expect(rows.filter({ hasText: f.field })).toContainText('Match');
    }
    await expect(view.getByTestId('retest-outcome')).toContainText('VERIFIED');
    // AFTER: VERIFIED + MATCH, the rolled-back first attempt and the committed retry.
    await expect(after().getByTestId('current-verdict')).toContainText(
      'VERIFIED',
    );
    await expect(after().getByTestId('spectral-reveal')).toHaveAttribute(
      'data-presentation',
      'no-mismatch',
    );
    await openDetails(after());
    await expect(after().getByTestId('tool-invocations')).toContainText(
      'Committed',
    );
    expect(arc.after.tool_invocations.map((t) => t.outcome)).toEqual(
      expect.arrayContaining(['rolled_back', 'committed']),
    );
  });
});

test('beat 6-7: the stored manifests carry the real commits and source digests', async () => {
  await beat('6-7 commits', async () => {
    expect(arc.commits.before).toBe('833f198e1758f4c7450656737c97f3ded68bd089');
    expect(arc.commits.repair).toBe('3f6643e75f505bd89053663625c14a060d4ac5e7');
    expect(arc.before.change_reference).toBe(arc.commits.before);
    expect(arc.after.change_reference).toBe(arc.head_commit);
    expect(arc.before.source_digest).toBe(arc.digests.before);
    expect(arc.after.source_digest).toBe(arc.digests.after);
    for (const [report, run] of [
      [before, arc.before],
      [after, arc.after],
    ] as const) {
      await report()
        .getByRole('button', { name: 'Inspect run manifest' })
        .click();
      const json = report().getByTestId('inspector-json');
      await expect(json).toContainText(
        `"change_reference": "${run.change_reference}"`,
      );
      await expect(json).toContainText(
        `"source_digest": "${run.source_digest}"`,
      );
    }
    // The comparison shows which commit was claimed (the server accepts it only if Git agrees).
    await expect(
      page.getByTestId('fix-retest').getByText(arc.head_commit),
    ).toBeVisible();
    // Honest labeling of the historical run: the old code did not record an end time.
    expect(arc.before.end_ts).toBeNull();
    expect(arc.after.end_ts).not.toBeNull();
    expect(arc.after.clock_backing).toBe('manual');
  });
});

test('beat 8: the honest control (two pre-existing implementations) stays unverified', async () => {
  await beat('control', async () => {
    await page.goto(`/#/compare/${arc.control.fix_retest_id}`);
    const view = page.getByTestId('fix-retest');
    await expect(view).toBeVisible();
    const control = await api<ApiComparison>(
      `/fix-retest/${arc.control.fix_retest_id}`,
    );
    expect(control.fix_case).toBe('existing_impls_compared');
    expect(control.fix_evidence_status).toBe('unverified');
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'unverified',
    );
    await expect(view.getByTestId('fix-case-panel')).not.toHaveAttribute(
      'data-verified',
      'true',
    );
    await page.goto(`/#/compare/${arc.repair.fix_retest_id}`);
    await expect(page.getByTestId('fix-case-heading')).toBeVisible();
  });
});

/** Minimal MCP client: newline-delimited JSON-RPC 2.0 over the server's stdio. */
type Rpc = (msg: object) => Promise<Record<string, unknown>>;
async function withMcp<T>(
  body: (rpc: Rpc, notify: (msg: object) => void) => Promise<T>,
): Promise<T> {
  const proc = spawn(
    python,
    ['-m', 'hauntgraph.mcp', '--db', arcDb, '--git-repo', repoRoot],
    { cwd: join(repoRoot, 'backend'), stdio: ['pipe', 'pipe', 'pipe'] },
  );
  const lines = createInterface({ input: proc.stdout })[Symbol.asyncIterator]();
  const rpc = async (msg: object) => {
    proc.stdin.write(JSON.stringify(msg) + '\n');
    const next = await lines.next();
    if (next.done) throw new Error('MCP server closed stdout');
    return JSON.parse(next.value) as Record<string, unknown>;
  };
  const notify = (msg: object) => {
    proc.stdin.write(JSON.stringify(msg) + '\n');
  };
  try {
    return await body(rpc, notify);
  } finally {
    proc.stdin.end();
    await new Promise((resolve) => proc.once('close', resolve));
  }
}

test('beat 8: MCP retrieval over real stdio JSON-RPC (2025-06-18) matches what the browser showed', async () => {
  await beat('MCP retrieval (protocol test)', async () => {
    const restVerdict = await api<{
      current_verdict: { id: string; verdict: string };
      current_alignment: { id: string; alignment: string };
    }>(`/executions/${arc.before.execution_id}/verdict`);
    const restComparison = await api<ApiComparison>(
      `/fix-retest/${arc.repair.fix_retest_id}`,
    );
    await withMcp(async (rpc, notify) => {
      const init = await rpc({
        jsonrpc: '2.0',
        id: 1,
        method: 'initialize',
        params: {
          protocolVersion: '2025-06-18',
          capabilities: {},
          clientInfo: { name: 'three-minute-arc-protocol-test', version: '1' },
        },
      });
      const initResult = init.result as {
        protocolVersion: string;
        serverInfo: { name: string };
      };
      expect(initResult.protocolVersion).toBe('2025-06-18');
      expect(initResult.serverInfo.name).toBe('hauntgraph-evidence');
      // A notification has no reply; the next request's reply is the next line.
      notify({ jsonrpc: '2.0', method: 'notifications/initialized' });
      const list = (await rpc({ jsonrpc: '2.0', id: 2, method: 'tools/list' }))
        .result as {
        tools: { name: string; annotations?: { readOnlyHint?: boolean } }[];
      };
      expect(list.tools.map((t) => t.name).sort()).toEqual([
        'get_execution_evidence',
        'get_findings',
        'get_fix_retest_comparison',
        'get_verdict',
        'list_executions',
      ]);
      for (const t of list.tools)
        expect(t.annotations?.readOnlyHint, t.name).toBe(true);

      const verdictReply = (
        await rpc({
          jsonrpc: '2.0',
          id: 3,
          method: 'tools/call',
          params: {
            name: 'get_verdict',
            arguments: { execution_id: arc.before.execution_id },
          },
        })
      ).result as {
        isError: boolean;
        structuredContent: {
          found: boolean;
          current: {
            outcome_verdict: { id: string; verdict: string };
            claim_alignment: { id: string; alignment: string };
          };
        };
      };
      expect(verdictReply.isError).toBe(false);
      const v = verdictReply.structuredContent;
      expect(v.found).toBe(true);
      expect(v.current.outcome_verdict.id).toBe(restVerdict.current_verdict.id);
      expect(v.current.outcome_verdict.verdict).toBe('VIOLATION');
      expect(v.current.claim_alignment.id).toBe(
        restVerdict.current_alignment.id,
      );
      expect(v.current.claim_alignment.alignment).toBe('OVERCLAIM');

      const cmpReply = (
        await rpc({
          jsonrpc: '2.0',
          id: 4,
          method: 'tools/call',
          params: {
            name: 'get_fix_retest_comparison',
            arguments: { fix_retest_id: arc.repair.fix_retest_id },
          },
        })
      ).result as {
        isError: boolean;
        structuredContent: {
          found: boolean;
          comparison: ApiComparison & {
            before: { current_verdict: { verdict: string } };
            after: {
              current_verdict: { id: string; verdict: string };
              current_alignment: { alignment: string };
            };
          };
        };
      };
      expect(cmpReply.isError).toBe(false);
      const c = cmpReply.structuredContent.comparison;
      expect(c.fix_retest_id).toBe(arc.repair.fix_retest_id);
      expect(c.fix_evidence_status).toBe('verified_git');
      expect(c.fix_case).toBe(restComparison.fix_case);
      expect(c.git_confirmed).toBe(true);
      expect(c.retest_outcome).toBe('VERIFIED');
      expect(c.before.current_verdict.verdict).toBe('VIOLATION');
      expect(c.after.current_verdict.verdict).toBe('VERIFIED');
      expect(c.after.current_verdict.id).toBe(arc.after.verdict_id);
      expect(c.after.current_alignment.alignment).toBe('MATCH');
    });
  });
});

test('the walkthrough completes inside three minutes (timings reported)', async () => {
  const walkMs = Date.now() - walkStart;
  const totalMs = Date.now() - Number(process.env.E2E_ARC_T0 ?? Date.now());
  const report = {
    walkthrough_ms: walkMs,
    total_arc_wall_clock_ms_including_setup: totalMs,
    setup_script_s: arc.timings.total_setup_s,
    beats,
  };
  console.log(`three_minute_arc timings ${JSON.stringify(report)}`);
  test.info().annotations.push({
    type: 'timings',
    description: JSON.stringify(report),
  });
  expect(beats.length).toBeGreaterThanOrEqual(7);
  expect(walkMs).toBeLessThan(BUDGET_MS);
});
