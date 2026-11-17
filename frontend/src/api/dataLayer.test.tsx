import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  invalidateExecution,
  queryKeys,
  useExecution,
  useFixRetest,
  useFixRetestForPair,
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

  it('creates a comparison once per pair and seeds the by-id cache', async () => {
    stubApi();
    const client = newClient();
    function Pair() {
      const q = useFixRetestForPair('exe_A', 'exe_B');
      const byId = useFixRetest(q.data?.fix_retest_id ?? null);
      return (
        <p data-testid="p">
          {q.data?.fix_retest_id}:{byId.data?.fix_retest_id}
        </p>
      );
    }
    const { rerender } = render(wrap(client, <Pair />));
    await waitFor(() =>
      expect(screen.getByTestId('p')).toHaveTextContent('rtt_X:rtt_X'),
    );
    rerender(wrap(client, <Pair />));
    expect(calls).toEqual(['POST /fix-retest']);
    expect(client.getQueryData(queryKeys.fixRetest('rtt_X'))).toBeDefined();
  });
});
