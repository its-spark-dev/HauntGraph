import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type {
  EvidenceView,
  FixRetestComparison,
  VerdictView,
} from '../api/types';
import { ComparisonPanels } from './ComparisonPanels';
import EvidenceGraph from './EvidenceGraph';
import { Difference, FixRetestView } from './Difference';
import { indexEvidence } from './evidenceIndex';

/**
 * PENDING cannot be produced by the real Fault_Lab scenario (both of its runs
 * end with a closed window), so these use a response in the exact stored
 * shape of GET /executions/{id}/verdict with verdict = PENDING.
 */
const pendingVerdict: VerdictView = {
  execution_id: 'exe_P',
  current_verdict: {
    id: 'vdt_P',
    verdict: 'PENDING',
    per_condition: { cnd_P: 'PENDING' },
    evaluation_time: '2025-01-01T12:00:01Z',
    seq_cutoff: 2,
    recorded_at: '2025-01-01T12:00:01Z',
  },
  current_alignment: null,
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
};
const claim = {
  id: 'clm_P',
  execution_id: 'exe_P',
  reported_status: 'success',
  detail: {},
  capture_ts: '2025-01-01T12:00:00Z',
  ingestion_seq: 1,
};

describe('ComparisonPanels', () => {
  it('shows the report and the verdict in two labeled panels', () => {
    render(
      <ComparisonPanels
        label="Buggy"
        claim={claim}
        verdict={{
          ...pendingVerdict,
          current_verdict: {
            ...pendingVerdict.current_verdict!,
            verdict: 'VIOLATION',
            per_condition: { cnd_P: 'VIOLATION' },
          },
        }}
        onInspect={() => undefined}
      />,
    );
    expect(screen.getByText('Self-reported · unverified')).toBeVisible();
    expect(screen.getByText('Independently verified')).toBeVisible();
    expect(screen.getByTestId('reported-status')).toHaveTextContent('SUCCESS');
    expect(screen.getByTestId('current-verdict')).toHaveTextContent(
      'VIOLATION',
    );
    expect(screen.queryByTestId('pending-notice')).toBeNull();
  });

  it('shows PENDING (open window) as pending, never as passed or failed', () => {
    const { container } = render(
      <ComparisonPanels
        label="Buggy"
        claim={claim}
        verdict={pendingVerdict}
        onInspect={() => undefined}
      />,
    );
    expect(screen.getByTestId('current-verdict')).toHaveTextContent(
      /^PENDING$/,
    );
    expect(screen.getByTestId('pending-notice')).toHaveTextContent(
      /not a pass and not a failure/,
    );
    const states = [...container.querySelectorAll('[data-domain="verdict"]')];
    expect(states.map((e) => e.getAttribute('data-state'))).toEqual([
      'PENDING',
    ]);
    expect(screen.queryByText(/^(VERIFIED|VIOLATION|SATISFIED)$/)).toBeNull();
  });

  it('shows an explicit empty state with no claim and no verdict', () => {
    render(
      <ComparisonPanels
        label="Empty"
        claim={undefined}
        verdict={{ ...pendingVerdict, current_verdict: null }}
        onInspect={() => undefined}
      />,
    );
    expect(screen.getByText('No claim was recorded.')).toBeVisible();
    expect(
      screen.getByText('No verdict has been evaluated yet.'),
    ).toBeVisible();
  });
});

describe('indexEvidence', () => {
  it('indexes only records the API returned, including historical verdicts', () => {
    const evidence: EvidenceView = {
      execution_id: 'exe_P',
      is_fixture: true,
      claims: [claim],
      observations: [],
      tool_invocations: [],
      findings: [],
    };
    const verdict: VerdictView = {
      ...pendingVerdict,
      evaluation_history: [
        {
          ...pendingVerdict.current_verdict!,
          id: 'vdt_OLD',
          is_current: false,
        },
        { ...pendingVerdict.current_verdict!, is_current: true },
      ],
    };
    const index = indexEvidence(evidence, verdict, undefined);
    expect([...index.keys()].sort()).toEqual(['clm_P', 'vdt_OLD', 'vdt_P']);
  });
});

const comparison = (over: Partial<FixRetestComparison>): FixRetestComparison =>
  ({
    fix_retest_id: 'rtt_X',
    before_execution_id: 'exe_A',
    after_execution_id: 'exe_B',
    before: {
      execution_id: 'exe_A',
      implementation_version_label: 'buggy-v1',
      report_db_identity: 'r1',
      is_fixture: true,
      current_verdict: null,
      current_alignment: null,
      observation_ids: [],
      finding_ids: [],
    },
    after: {
      execution_id: 'exe_B',
      implementation_version_label: 'corrected-v1',
      report_db_identity: 'r2',
      is_fixture: true,
      current_verdict: null,
      current_alignment: null,
      observation_ids: [],
      finding_ids: [],
    },
    equivalence_ok: true,
    equivalence: {
      equivalent: true,
      field_matches: { fault_seed: true },
      field_details: [
        { field: 'fault_seed', before: 1234, after: 1234, matches: true },
      ],
      before_digest: 'a',
      after_digest: 'a',
    },
    source_changed: false,
    fix_case: 'reexecution_no_new_fix',
    fix_evidence_status: 'unverified',
    git_confirmed: false,
    claimed_change_reference: null,
    reason: 'Identical source digests',
    proof_requested_but_unverified: false,
    retest_outcome: 'NOT_PROVEN',
    retest_gate_reason: 'no verified change',
    ...over,
  }) as FixRetestComparison;

describe('FixRetestView', () => {
  it('never promotes an unverified fix to a verified development-time fix', () => {
    render(<FixRetestView r={comparison({})} />);
    expect(screen.getByTestId('fix-evidence-status')).toHaveTextContent(
      'unverified',
    );
    expect(screen.getByTestId('source-changed')).toHaveTextContent(
      /^No: the source digests are identical/,
    );
    expect(screen.getByText('Unverified provenance')).toBeVisible();
    expect(screen.queryByText('Verified provenance')).toBeNull();
    expect(screen.getByText('Laboratory fixture.')).toBeVisible();
    expect(screen.getByTestId('equivalence-table')).toHaveTextContent('Match');
  });
});

describe('Difference stored comparison', () => {
  const evidence: EvidenceView = {
    execution_id: 'x',
    is_fixture: true,
    claims: [claim],
    observations: [],
    tool_invocations: [],
    findings: [],
  };
  afterEach(() => vi.unstubAllGlobals());

  function stub(post: Response) {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      const path = new URL(url).pathname;
      if (init?.method === 'POST') return Promise.resolve(post.clone());
      const body = path.endsWith('/verdict') ? pendingVerdict : evidence;
      return Promise.resolve(
        new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      );
    });
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  }
  const renderDiff = () =>
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Difference buggyId="exe_A" correctedId="exe_B" />
      </QueryClientProvider>,
    );

  it('does not POST on mount', async () => {
    const fetchMock = stub(new Response('{}', { status: 500 }));
    renderDiff();
    await screen.findByTestId('compare-runs');
    expect(
      fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST'),
    ).toHaveLength(0);
  });

  it('on 409 not_equivalent shows the field mismatch and no comparison', async () => {
    const fetchMock = stub(
      new Response(
        JSON.stringify({
          error: {
            code: 'not_equivalent',
            message: 'The runs are not equivalent',
            equivalence: {
              equivalent: false,
              field_matches: { fault_seed: false },
              field_details: [
                { field: 'fault_seed', before: 1, after: 2, matches: false },
              ],
              before_digest: 'a',
              after_digest: 'b',
            },
          },
        }),
        { status: 409, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    renderDiff();
    fireEvent.click(await screen.findByTestId('compare-runs'));
    const notice = await screen.findByTestId('not-equivalent');
    expect(notice).toHaveTextContent('fault_seed');
    expect(notice).toHaveTextContent('Mismatch');
    expect(notice).toHaveTextContent('No comparison was stored');
    expect(screen.queryByTestId('fix-retest')).toBeNull();
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST'),
      ).toHaveLength(1),
    );
  });
});

describe('EvidenceGraph empty state', () => {
  it('says so explicitly when the API returns no nodes', () => {
    render(
      <EvidenceGraph
        graph={{
          execution_id: 'exe_E',
          nodes: [],
          edges: [],
          current: { verdict_record_id: null, alignment_record_id: null },
        }}
        selectedId={null}
        onSelect={() => undefined}
      />,
    );
    expect(screen.getByTestId('graph-empty')).toHaveTextContent(
      'The evidence graph is empty',
    );
  });
});
