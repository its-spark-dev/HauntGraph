import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { EvidenceView, VerdictView } from '../api/types';
import { BeforeAfterSummary } from './BeforeAfterSummary';
import { ResultSummary } from './ResultSummary';
/** Phase 2 (P1): before/after resolution and the consolidated result summary. */
const tool = (id: string, n: number, outcome: string) => ({
  id,
  execution_id: 'x',
  tool_name: 'persist_report',
  attempt_number: n,
  outcome,
  capture_ts: '2025-01-01T12:00:01Z',
  ingestion_seq: n,
});
const evidence = (
  id: string,
  tools: ReturnType<typeof tool>[],
  obsType: string,
): EvidenceView =>
  ({
    execution_id: id,
    is_fixture: true,
    claims: [
      {
        id: `clm_${id}`,
        execution_id: id,
        reported_status: 'success',
        detail: {},
        capture_ts: '2025-01-01T12:00:00Z',
        ingestion_seq: 0,
      },
    ],
    tool_invocations: tools,
    observations: [
      {
        id: `obs_${id}`,
        execution_id: id,
        condition_id: 'cnd',
        source: 'report_db_checker',
        observation_type: obsType,
        classification: 'Recorded_Fact',
        status: 'active',
        is_fixture: true,
        timestamp_trusted: true,
        capture_ts: '2025-01-01T12:00:05Z',
        ingestion_seq: 9,
        ingestion_ts: '2025-01-01T12:00:05Z',
        audit_ts: null,
        payload: {},
        provenance: {
          producer_id: 'p',
          source_of_truth_id: 's',
          snapshot_id: 'n',
          condition_binding: null,
          verified: true,
        },
      },
    ],
    findings: [],
  }) as unknown as EvidenceView;
const verdict = (id: string, v: string, a: string): VerdictView => ({
  execution_id: id,
  current_verdict: {
    id: `vdt_${id}`,
    verdict: v,
    per_condition: {},
    evaluation_time: 't',
    seq_cutoff: 9,
    recorded_at: 't',
  },
  current_alignment: { id: `aln_${id}`, alignment: a, recorded_at: 't' },
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
});
const json = (b: unknown) =>
  new Response(JSON.stringify(b), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  });
/** A fetch stub that holds the AFTER evidence until `release` is called. */
function stub(afterV: [string, string], hold = false) {
  let release: () => void = () => undefined;
  const gate = hold
    ? new Promise<void>((r) => {
        release = r;
      })
    : Promise.resolve();
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = String(url);
      if (u.includes('/exe_B/evidence'))
        return json(
          evidence(
            'exe_B',
            [tool('tli_b1', 1, 'rolled_back')],
            'authoritative_negative',
          ),
        );
      if (u.includes('/exe_B/verdict'))
        return json(verdict('exe_B', 'VIOLATION', 'OVERCLAIM'));
      if (u.includes('/exe_A/evidence')) {
        await gate;
        return json(
          evidence(
            'exe_A',
            [tool('tli_a1', 1, 'rolled_back'), tool('tli_a2', 2, 'committed')],
            'positive',
          ),
        );
      }
      if (u.includes('/exe_A/verdict'))
        return json(verdict('exe_A', afterV[0], afterV[1]));
      return new Response('{}', { status: 404 });
    }),
  );
  return release;
}
const wrap = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      {ui}
    </QueryClientProvider>,
  );
afterEach(() => vi.unstubAllGlobals());
describe('BeforeAfterSummary resolution', () => {
  it('renders nothing until the data is present, then shows the real attempts', async () => {
    const release = stub(['VERIFIED', 'MATCH'], true);
    wrap(<BeforeAfterSummary beforeId="exe_B" afterId="exe_A" />);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByTestId('before-after-summary')).toBeNull();
    release();
    const root = await screen.findByTestId('before-after-summary');
    expect(root.getAttribute('data-resolution')).toBe('exposed-verified');
    const before = screen.getByTestId('summary-buggy');
    const after = screen.getByTestId('summary-corrected');
    expect(
      [...before.querySelectorAll('.ba__attempt')].map((e) => e.textContent),
    ).toEqual(['Attempt 1 rolled back', 'No retry recorded']);
    expect(
      [...after.querySelectorAll('.ba__attempt')].map((e) => e.textContent),
    ).toEqual(['Attempt 1 rolled back', 'Attempt 2 committed']);
    expect(after.textContent).toContain(
      'attempt 1 rolled back, attempt 2 committed',
    );
  });
  it('does not claim a resolution when the after run is not VERIFIED / MATCH', async () => {
    stub(['VIOLATION', 'OVERCLAIM']);
    wrap(<BeforeAfterSummary beforeId="exe_B" afterId="exe_A" />);
    const root = await screen.findByTestId('before-after-summary');
    expect(root.getAttribute('data-resolution')).toBe('none');
    expect(screen.queryByTestId('ba-arc')).toBeNull();
  });
  it('has no provenance disclosure and no verified label without a stored comparison', async () => {
    stub(['VERIFIED', 'MATCH']);
    wrap(<BeforeAfterSummary beforeId="exe_B" afterId="exe_A" />);
    await waitFor(() => screen.getByTestId('before-after-summary'));
    expect(screen.queryByTestId('ba-provenance')).toBeNull();
    expect(screen.queryByText(/verified_git/)).toBeNull();
  });
});
describe('ResultSummary consolidation', () => {
  it('keeps every fact reachable inside the closed disclosure', () => {
    const e = evidence(
      'exe_B',
      [tool('tli_b1', 1, 'rolled_back')],
      'authoritative_negative',
    );
    render(
      <ResultSummary
        label="Buggy"
        verdict={verdict('exe_B', 'VIOLATION', 'OVERCLAIM')}
        evidence={e}
      />,
    );
    const more = screen.getByTestId('result-more') as HTMLDetailsElement;
    expect(more.open).toBe(false);
    expect(more.contains(screen.getByTestId('result-facts'))).toBe(true);
    expect(more.contains(screen.getByTestId('verdict-plain'))).toBe(true);
    // The explanations the first screen needs stay outside it.
    expect(more.contains(screen.getByTestId('alignment-plain'))).toBe(false);
    expect(more.contains(screen.getByTestId('phantom-explainer'))).toBe(false);
  });
});
