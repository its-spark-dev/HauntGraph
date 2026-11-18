import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  invalidateExecution,
  useCreateFixRetest,
  useExecution,
  useFixRetest,
  useVerdict,
} from './hooks';
import type {
  ExecutionDetail,
  FixRetestComparison,
  VerdictView,
} from './types';

const detail: ExecutionDetail = {
  execution_id: 'exe_SMOKE',
  contract_id: 'ctr_1',
  contract_version: '1',
  scenario: 'phantom_success',
  implementation_version_label: 'buggy-1',
  is_fixture: true,
  start_ts: null,
  end_ts: null,
  report_db_identity: 'rdb_1',
  clock_backing: 'manual',
};
const verdict: VerdictView = {
  execution_id: 'exe_SMOKE',
  current_verdict: null,
  current_alignment: null,
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
};
const comparison = {
  fix_retest_id: 'rtt_X',
  fix_evidence_status: 'unverified',
} as FixRetestComparison;

const calls: string[] = [];
function stubApi() {
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${new URL(url).pathname}`);
      const path = new URL(url).pathname;
      const body = path.endsWith('/verdict')
        ? verdict
        : path.startsWith('/fix-retest')
          ? comparison
          : detail;
      return Promise.resolve(
        new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      );
    }),
  );
}
afterEach(() => {
  vi.unstubAllGlobals();
  calls.length = 0;
});

const wrap = (client: QueryClient, ui: React.ReactNode) => (
  <QueryClientProvider client={client}>{ui}</QueryClientProvider>
);
const newClient = () =>
  new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } });

function ExecutionProbe({ id }: { id: string }) {
  const q = useExecution(id);
  if (q.isPending) return <p>loading</p>;
  if (q.isError) return <p>error</p>;
  return (
    <p data-testid="exec">
      {q.data.execution_id} {q.data.scenario}
    </p>
  );
}

describe('data layer smoke render', () => {
  it('fetches an execution through the real hook and renders server data', async () => {
    stubApi();
    render(wrap(newClient(), <ExecutionProbe id="exe_SMOKE" />));
    expect(await screen.findByTestId('exec')).toHaveTextContent(
      'exe_SMOKE phantom_success',
    );
    expect(calls).toEqual(['GET /executions/exe_SMOKE']);
  });

  it('dedupes one sub-resource across components and keeps sub-resources separate', async () => {
    stubApi();
    function Two() {
      const a = useVerdict('exe_SMOKE');
      const b = useVerdict('exe_SMOKE');
      const e = useExecution('exe_SMOKE');
      return (
        <p data-testid="done">{a.data && b.data && e.data ? 'ok' : '…'}</p>
      );
    }
    render(wrap(newClient(), <Two />));
    await waitFor(() =>
      expect(screen.getByTestId('done')).toHaveTextContent('ok'),
    );
    expect([...calls].sort()).toEqual([
      'GET /executions/exe_SMOKE',
      'GET /executions/exe_SMOKE/verdict',
    ]);
  });

  it('invalidating an execution refetches all of its sub-resources only', async () => {
    stubApi();
    const client = newClient();
    function P() {
      useVerdict('exe_SMOKE');
      useExecution('exe_SMOKE');
      useExecution('exe_OTHER');
      return null;
    }
    render(wrap(client, <P />));
    await waitFor(() => expect(calls).toHaveLength(3));
    await invalidateExecution(client, 'exe_SMOKE');
    await waitFor(() => expect(calls).toHaveLength(5));
    expect(calls.filter((c) => c.includes('exe_OTHER'))).toHaveLength(1);
  });

  it('POSTs a comparison only on the explicit action, then reads it by id across remount and invalidation', async () => {
    stubApi();
    const client = newClient();
    function Section({
      id,
      onCreated,
    }: {
      id: string | null;
      onCreated: (id: string) => void;
    }) {
      const create = useCreateFixRetest();
      const stored = useFixRetest(id);
      return (
        <>
          <button
            type="button"
            onClick={() =>
              create.mutate(
                { before_execution_id: 'exe_A', after_execution_id: 'exe_B' },
                { onSuccess: (r) => onCreated(r.fix_retest_id) },
              )
            }
          >
            compare
          </button>
          <p data-testid="p">{stored.data?.fix_retest_id ?? 'none'}</p>
        </>
      );
    }
    function Host() {
      const [id, setId] = useState<string | null>(null);
      const [shown, setShown] = useState(true);
      return (
        <>
          <button type="button" onClick={() => setShown((v) => !v)}>
            toggle
          </button>
          {shown ? <Section id={id} onCreated={setId} /> : null}
        </>
      );
    }
    render(wrap(client, <Host />));
    // Mounting alone never POSTs.
    await act(() => Promise.resolve());
    expect(calls).toEqual([]);
    fireEvent.click(screen.getByText('compare'));
    await waitFor(() =>
      expect(screen.getByTestId('p')).toHaveTextContent('rtt_X'),
    );
    // Remount twice and mark everything stale: only GETs by id may follow.
    for (let i = 0; i < 2; i++) {
      fireEvent.click(screen.getByText('toggle'));
      fireEvent.click(screen.getByText('toggle'));
    }
    await act(() => client.invalidateQueries());
    await waitFor(() =>
      expect(screen.getByTestId('p')).toHaveTextContent('rtt_X'),
    );
    expect(calls.filter((c) => c === 'POST /fix-retest')).toHaveLength(1);
    expect(
      calls.every(
        (c) => c === 'POST /fix-retest' || c === 'GET /fix-retest/rtt_X',
      ),
    ).toBe(true);
    expect(calls).toContain('GET /fix-retest/rtt_X');
  });
});
