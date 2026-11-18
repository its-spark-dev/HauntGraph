import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ExecutionDetail, FixRetestComparison } from '../api/types';
import { FixRetestView } from './Difference';
import { compareIdFromHash } from './compareRoute';
import { LabTimeBadge, OriginBadge } from './RunBadges';
import { presentFix } from './fixLabeling';
import CompareStored from './CompareStored';

/**
 * Stored-shape responses for the four fix cases (GET /fix-retest/{id}). Case 1
 * and case 2 are also covered against the real backend in
 * e2e/fix_retest_labeling.spec.ts; cases 3 and 4 have no public API path, so
 * they are checked here.
 */
const side = (
  id: string,
  label: string,
  verdict: string,
  alignment: string,
) => ({
  execution_id: id,
  implementation_version_label: label,
  report_db_identity: `rdb_${id}`,
  is_fixture: true,
  current_verdict: {
    id: `vdt_${id}`,
    verdict,
    per_condition: {},
    evaluation_time: '2025-01-01T12:00:06Z',
    seq_cutoff: 5,
    recorded_at: '2025-01-01T12:00:06Z',
  },
  current_alignment: {
    id: `aln_${id}`,
    alignment,
    recorded_at: '2025-01-01T12:00:06Z',
  },
  observation_ids: [],
  finding_ids: [],
});

const base = (over: Partial<FixRetestComparison>): FixRetestComparison => ({
  fix_retest_id: 'rtt_01ARZ3NDEKTSV4RRFFQ69G5FAV',
  before_execution_id: 'exe_B',
  after_execution_id: 'exe_A',
  before: side('exe_B', 'buggy-v1', 'VIOLATION', 'OVERCLAIM'),
  after: side('exe_A', 'corrected-v1', 'VERIFIED', 'MATCH'),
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
  source_changed: true,
  fix_case: 'existing_impls_compared',
  fix_evidence_status: 'unverified',
  git_confirmed: false,
  claimed_change_reference: null,
  reason: 'no server-readable repository available to confirm the change',
  proof_requested_but_unverified: false,
  retest_outcome: 'VERIFIED',
  retest_gate_reason: 'start, end and observations recorded',
  ...over,
});

const CASES = {
  verified: base({
    fix_case: 'verified_development_fix',
    fix_evidence_status: 'verified_git',
    git_confirmed: true,
    claimed_change_reference: 'f'.repeat(40),
  }),
  existing: base({}),
  historical: base({ fix_case: 'recorded_historical' }),
  rerun: base({
    fix_case: 'reexecution_no_new_fix',
    source_changed: false,
  }),
};

describe('presentFix', () => {
  it('is verified only when case, status and git_confirmed all agree', () => {
    expect(presentFix(CASES.verified)).toMatchObject({
      kind: 'verified_git',
      verified: true,
      statusText: 'verified_git',
    });
    for (const bad of [
      { ...CASES.verified, git_confirmed: false },
      { ...CASES.verified, fix_case: 'existing_impls_compared' },
      { ...CASES.verified, fix_evidence_status: 'unverified' },
      { ...CASES.verified, fix_evidence_status: 'VERIFIED_GIT' },
    ]) {
      const p = presentFix(bad);
      expect(p.verified).toBe(false);
      expect(p.statusText).toBe('unverified');
    }
  });

  it('labels each unverified case distinctly and treats unknown cases as unverified', () => {
    expect(presentFix(CASES.existing).kind).toBe('existing_impls_compared');
    expect(presentFix(CASES.historical).kind).toBe('recorded_historical');
    expect(presentFix(CASES.rerun).kind).toBe('reexecution_no_new_fix');
    const odd = presentFix({ ...CASES.existing, fix_case: 'something_new' });
    expect(odd).toMatchObject({ kind: 'unrecognized', verified: false });
  });
});

describe('FixRetestView four cases', () => {
  it('case 1 shows verified_git, Git confirmation and the verified seal', () => {
    render(<FixRetestView r={CASES.verified} />);
    expect(screen.getByTestId('fix-evidence-status')).toHaveTextContent(
      /^verified_git$/,
    );
    expect(screen.getByTestId('fix-case-heading')).toHaveTextContent(
      'Git-verified development repair',
    );
    expect(screen.getByTestId('git-confirmed')).toHaveTextContent('Yes');
    expect(screen.getByText('Verified provenance')).toBeVisible();
    expect(screen.getByTestId('before-after')).toHaveTextContent('Violation');
    expect(screen.getByTestId('before-after')).toHaveTextContent('Verified');
  });

  it.each([
    [
      'existing',
      'Comparison of existing implementations',
      /not a live code edit/,
    ],
    ['historical', 'Historical recorded comparison', /not a live run/],
    ['rerun', 'Re-execution of the same implementation', /a rerun, not a fix/],
  ] as const)(
    '%s is labeled and never shown as verified',
    (key, heading, detail) => {
      const { container } = render(<FixRetestView r={CASES[key]} />);
      expect(screen.getByTestId('fix-case-heading')).toHaveTextContent(heading);
      expect(screen.getByTestId('fix-case-detail')).toHaveTextContent(detail);
      expect(screen.getByTestId('fix-evidence-status')).toHaveTextContent(
        /^unverified$/,
      );
      expect(screen.getByText('Unverified provenance')).toBeVisible();
      expect(container.textContent).not.toMatch(/verified_git/);
      expect(screen.getByTestId('fix-case-panel')).toHaveAttribute(
        'data-verified',
        'false',
      );
    },
  );

  it('never shows verified_git when the server says unverified, even with a Git reference', () => {
    const { container } = render(
      <FixRetestView
        r={base({
          claimed_change_reference: 'a'.repeat(40),
          git_confirmed: false,
        })}
      />,
    );
    expect(container.textContent).not.toMatch(/verified_git/);
  });

  it('shows that a requested proof was declined', () => {
    render(
      <FixRetestView r={base({ proof_requested_but_unverified: true })} />,
    );
    expect(screen.getByTestId('proof-declined')).toHaveTextContent(
      'could not verify',
    );
  });

  it('shows the server retest outcome and the stored start and end, with a missing end stated', () => {
    const exec = (end: string | null): ExecutionDetail => ({
      execution_id: 'x',
      contract_id: 'c',
      contract_version: '1',
      scenario: 'phantom_success',
      implementation_version_label: 'l',
      is_fixture: true,
      start_ts: '2025-01-01T12:00:00Z',
      end_ts: end,
      report_db_identity: 'r',
      clock_backing: 'manual',
    });
    render(
      <FixRetestView
        r={base({
          retest_outcome: 'INCONCLUSIVE',
          retest_gate_reason: 'retest lacks end timestamp',
        })}
        executions={{ before: exec('2025-01-01T12:00:06Z'), after: exec(null) }}
      />,
    );
    expect(screen.getByTestId('retest-outcome')).toHaveTextContent(
      'INCONCLUSIVE',
    );
    expect(screen.getByTestId('retest-outcome')).toHaveTextContent(
      'retest lacks end timestamp',
    );
    const times = screen.getByTestId('retest-times');
    expect(times).toHaveTextContent('2025-01-01T12:00:06Z');
    expect(times).toHaveTextContent('not recorded');
    expect(screen.getByTestId('lab-time-badge')).toBeVisible();
  });
});

describe('origin and clock badges', () => {
  it('shows the accelerated badge for a stored accelerated execution and one badge per distinct backing', () => {
    const exec = (clock_backing: ExecutionDetail['clock_backing']) =>
      ({
        execution_id: 'x',
        contract_id: 'c',
        contract_version: '1',
        scenario: 'phantom_success',
        implementation_version_label: 'l',
        is_fixture: true,
        start_ts: '2025-01-01T12:00:00Z',
        end_ts: '2025-01-01T12:00:06Z',
        report_db_identity: 'r',
        clock_backing,
      }) satisfies ExecutionDetail;
    const { rerender } = render(
      <FixRetestView
        r={base({})}
        executions={{ before: exec('accelerated'), after: exec('accelerated') }}
      />,
    );
    expect(screen.getByTestId('lab-time-badge')).toHaveTextContent(
      'Laboratory time, accelerated',
    );
    rerender(
      <FixRetestView
        r={base({})}
        executions={{ before: exec('accelerated'), after: exec('manual') }}
      />,
    );
    expect(screen.getAllByTestId('lab-time-badge')).toHaveLength(2);
  });
  it('labels LIVE and RECORDED in text', () => {
    const { rerender } = render(<OriginBadge origin="live" />);
    expect(screen.getByTestId('origin-badge')).toHaveTextContent('LIVE');
    rerender(<OriginBadge origin="recorded" />);
    expect(screen.getByTestId('origin-badge')).toHaveTextContent('RECORDED');
  });

  it('names the recorded clock; "accelerated" only for accelerated', () => {
    const expected = {
      accelerated: 'Laboratory time, accelerated',
      manual: 'Laboratory time (logical clock, deterministic)',
      real_time: 'Wall-clock time',
      unknown: 'Clock not recorded',
    } as const;
    const { rerender } = render(<LabTimeBadge clockBacking="accelerated" />);
    for (const [backing, text] of Object.entries(expected)) {
      rerender(
        <LabTimeBadge clockBacking={backing as keyof typeof expected} />,
      );
      const badge = screen.getByTestId('lab-time-badge');
      expect(badge).toHaveTextContent(text);
      expect(badge).toHaveAttribute('data-clock-backing', backing);
      if (backing !== 'accelerated') {
        expect(badge).not.toHaveTextContent(/accelerated/i);
      }
    }
    rerender(<LabTimeBadge clockBacking={undefined} />);
    expect(screen.queryByTestId('lab-time-badge')).toBeNull();
  });

  it('defaults a stored comparison to RECORDED', () => {
    render(<FixRetestView r={CASES.existing} />);
    expect(screen.getByTestId('origin-badge')).toHaveTextContent('RECORDED');
  });
});

describe('compareIdFromHash', () => {
  it('reads the id from #/compare/<id> only', () => {
    expect(compareIdFromHash('#/compare/rtt_X')).toBe('rtt_X');
    expect(compareIdFromHash('#/compare/')).toBeNull();
    expect(compareIdFromHash('#/design-system')).toBeNull();
    expect(compareIdFromHash('')).toBeNull();
  });
});

describe('CompareStored', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('opens by id with GETs only and says so when nothing is stored', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: { code: 'not_found', message: 'fix-retest not found' },
          }),
          { status: 404, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <CompareStored fixRetestId="rtt_01ARZ3NDEKTSV4RRFFQ69G5FAV" />
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId('compare-missing')).toHaveTextContent(
      'No stored comparison',
    );
    expect(
      (fetchMock.mock.calls as unknown as [string, RequestInit?][]).every(
        ([, init]) => (init?.method ?? 'GET') === 'GET',
      ),
    ).toBe(true);
  });
});
