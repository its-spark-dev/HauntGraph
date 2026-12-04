import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type {
  EvidenceView,
  FixRetestComparison,
  VerdictView,
} from '../api/types';
import { EvidenceTrail } from './EvidenceTrail';
import { InvestigationProgress } from './InvestigationProgress';
import { RepairShowcase } from './RepairShowcase';
import { EMPTY_PROGRESS, deriveProgress, type ProgressInput } from './progress';
import { isDocumentedCase, showcaseEligible } from './showcase';
import { sideTheme } from './sideTheme';
import { buildTrail } from './trail';
import { deriveSpectral } from './spectral/deriveSpectral';
import { RevealReality } from './spectral/RevealReality';
import { deriveReveal } from './spectral/reveal';

const EXE = 'exe_T';
const ev = (over: Partial<EvidenceView> = {}): EvidenceView => ({
  execution_id: EXE,
  is_fixture: true,
  claims: [
    {
      id: 'clm_T',
      execution_id: EXE,
      reported_status: 'success',
      detail: {},
      capture_ts: '2025-01-01T12:00:00Z',
      ingestion_seq: 1,
    },
  ],
  tool_invocations: [
    {
      id: 'tli_1',
      execution_id: EXE,
      tool_name: 'persist_report',
      attempt_number: 1,
      outcome: 'rolled_back',
      capture_ts: '2025-01-01T12:00:01Z',
      ingestion_seq: 2,
    },
  ],
  observations: [
    {
      id: 'obs_1',
      execution_id: EXE,
      condition_id: 'cnd_T',
      source: 'report_db_checker',
      observation_type: 'authoritative_negative',
      classification: 'Recorded_Fact',
      status: 'active',
      is_fixture: true,
      timestamp_trusted: true,
      capture_ts: '2025-01-01T12:00:05Z',
      ingestion_seq: 4,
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
  ...over,
});
const vd = (v: string, a: string | null): VerdictView => ({
  execution_id: EXE,
  current_verdict: {
    id: 'vdt_T',
    verdict: v,
    per_condition: { cnd_T: v === 'VIOLATION' ? 'VIOLATION' : 'SATISFIED' },
    evaluation_time: 't',
    seq_cutoff: 4,
    recorded_at: 't',
  },
  current_alignment: a ? { id: 'aln_T', alignment: a, recorded_at: 't' } : null,
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
});

const side = (verdict: string) => ({
  execution_id: 'exe_A',
  implementation_version_label: 'v',
  report_db_identity: 'r',
  is_fixture: true,
  current_verdict: {
    id: 'vdt_A',
    verdict,
    per_condition: {},
    evaluation_time: 't',
    seq_cutoff: 1,
    recorded_at: 't',
  },
  current_alignment: { id: 'aln_A', alignment: 'MATCH', recorded_at: 't' },
  observation_ids: ['obs_A'],
  finding_ids: [],
});
const cmp = (over: Partial<FixRetestComparison>): FixRetestComparison =>
  ({
    fix_retest_id: 'rtt_1',
    before_execution_id: 'exe_B',
    after_execution_id: 'exe_A',
    before: side('VIOLATION'),
    after: side('VERIFIED'),
    equivalence_ok: true,
    source_changed: true,
    fix_case: 'existing_impls_compared',
    fix_evidence_status: 'unverified',
    git_confirmed: false,
    claimed_change_reference: null,
    retest_outcome: 'VERIFIED',
    ...over,
  }) as FixRetestComparison;
const VERIFIED = cmp({
  fix_case: 'verified_development_fix',
  fix_evidence_status: 'verified_git',
  git_confirmed: true,
});
const CONTROL = cmp({});

const states = (i: ProgressInput) =>
  deriveProgress(i).map((s) => `${s.id}:${s.state}`);
const caseOpen: ProgressInput = {
  ...EMPTY_PROGRESS,
  caseOpened: true,
  beforeAlignment: 'OVERCLAIM',
};

describe('deriveProgress', () => {
  it('fresh visit: nothing is done, stage 1 is next', () => {
    expect(states(EMPTY_PROGRESS)).toEqual([
      'case_opened:current',
      'contradiction:pending',
      'evidence_exposed:pending',
      'repair_examined:pending',
      'outcome_verified:pending',
    ]);
  });
  it('buggy run alone: case opened; contradiction waits for the verdict', () => {
    expect(states({ ...caseOpen, beforeAlignment: null }).slice(0, 2)).toEqual([
      'case_opened:done',
      'contradiction:current',
    ]);
  });
  it('buggy OVERCLAIM: contradiction done, exposure is next until the reader acts', () => {
    expect(states(caseOpen).slice(0, 3)).toEqual([
      'case_opened:done',
      'contradiction:done',
      'evidence_exposed:current',
    ]);
    expect(states({ ...caseOpen, exposed: true })[2]).toBe(
      'evidence_exposed:done',
    );
  });
  it('a MATCH alignment is not a contradiction', () => {
    const s = deriveProgress({ ...caseOpen, beforeAlignment: 'MATCH' });
    expect(s[1]!.state).not.toBe('done');
    expect(s[1]!.detail).toContain('MATCH');
  });
  it('live comparison, unverified: stage 4 done but never called a verified repair', () => {
    const s = deriveProgress({
      ...caseOpen,
      exposed: true,
      comparison: CONTROL,
    });
    expect(s[3]!.state).toBe('done');
    expect(s[3]!.title).toContain('unverified source change');
    expect(s[3]!.title).not.toMatch(/^Repair/);
    expect(s[4]!.state).toBe('done');
  });
  it('stored verified_git: stage 4 is a Git-verified repair', () => {
    const s = deriveProgress({
      ...caseOpen,
      source: 'stored',
      comparison: VERIFIED,
    });
    expect(s[3]!.title).toBe('Repair Examined');
    expect(s[3]!.detail).toContain('Git');
    expect(s[2]!.state).toBe('current');
  });
  it('after run not VERIFIED, or retest not VERIFIED: stage 5 not done', () => {
    const a = deriveProgress({
      ...caseOpen,
      comparison: cmp({ after: side('VIOLATION') }),
    });
    expect(a[4]!.state).not.toBe('done');
    const b = deriveProgress({
      ...caseOpen,
      comparison: cmp({ retest_outcome: 'INCONCLUSIVE' }),
    });
    expect(b[4]!.state).not.toBe('done');
  });
  it('renders an ordered list with aria-current on one step and text status', () => {
    render(
      <InvestigationProgress
        source="session"
        stages={deriveProgress(caseOpen)}
      />,
    );
    const items = screen.getAllByRole('listitem');
    expect(items).toHaveLength(5);
    expect(
      items.filter((i) => i.getAttribute('aria-current') === 'step'),
    ).toHaveLength(1);
    expect(
      screen.getAllByTestId('stage-status').map((n) => n.textContent),
    ).toEqual(['Done', 'Done', 'Next', 'Not yet', 'Not yet']);
    expect(screen.getByText('Data from this session')).toBeVisible();
  });
});

describe('buildTrail', () => {
  it('buggy run: claim, rolled back tool, authoritative negative, VIOLATION / OVERCLAIM', () => {
    const t = buildTrail(ev(), vd('VIOLATION', 'OVERCLAIM'));
    expect(t.map((s) => s.present)).toEqual([true, true, true, true]);
    expect(t[0]!.title).toBe('Agent reported SUCCESS');
    expect(t[1]!.title).toContain('attempt 1 rolled back');
    expect(t[2]!.title).toContain('no committed row (authoritative)');
    expect(t[3]!.title).toBe(
      'Verification engine concluded VIOLATION / OVERCLAIM',
    );
    expect(t[3]!.records.map((r) => r.id)).toEqual(['vdt_T', 'aln_T']);
  });
  it('corrected run: rollback then commit, positive, VERIFIED / MATCH', () => {
    const base = ev();
    const t = buildTrail(
      ev({
        tool_invocations: [
          ...base.tool_invocations,
          {
            ...base.tool_invocations[0]!,
            id: 'tli_2',
            attempt_number: 2,
            outcome: 'committed',
            ingestion_seq: 3,
          },
        ],
        observations: [
          { ...base.observations[0]!, observation_type: 'positive' },
        ],
      }),
      vd('VERIFIED', 'MATCH'),
    );
    expect(t[1]!.title).toContain(
      'attempt 1 rolled back, then attempt 2 committed',
    );
    expect(t[2]!.title).toContain('committed row found');
    expect(t[3]!.title).toContain('VERIFIED / MATCH');
  });
  it('missing records are said to be missing, never invented', () => {
    const t = buildTrail(
      ev({ claims: [], tool_invocations: [], observations: [] }),
      { ...vd('VIOLATION', null), current_verdict: null },
    );
    expect(t.every((s) => !s.present && s.records.length === 0)).toBe(true);
    expect(t[2]!.title).toMatch(/^No independent observation/);
  });
  it('record buttons call onInspect with the stored id', () => {
    const onInspect = vi.fn();
    render(
      <EvidenceTrail
        label="Buggy"
        evidence={ev()}
        verdict={vd('VIOLATION', 'OVERCLAIM')}
        onInspect={onInspect}
        selectedId={null}
      />,
    );
    expect(screen.getByText(/not a proof of causation/)).toBeVisible();
    fireEvent.click(screen.getAllByTestId('trail-open')[1]!);
    expect(onInspect).toHaveBeenCalledWith('tli_1');
  });
});

describe('Reveal Reality', () => {
  afterEach(() => vi.useRealTimers());
  const model = (v: string, a: string | null, claim = 'success') =>
    deriveSpectral(
      vd(v, a),
      ev({ claims: claim ? ev().claims : [] }),
      undefined,
    );

  it('shows claim vs result before any reveal, with no steps', () => {
    render(
      <RevealReality
        model={model('VIOLATION', 'OVERCLAIM')}
        onInspect={() => undefined}
        selectedId={null}
      />,
    );
    expect(screen.getByTestId('reveal-summary').textContent).toContain(
      'Claimed SUCCESS. Independent verdict VIOLATION. Alignment OVERCLAIM.',
    );
    expect(screen.queryByTestId('reveal-steps')).toBeNull();
  });
  it('plays five steps over time; the end state is complete', () => {
    vi.useFakeTimers();
    const onRevealed = vi.fn();
    render(
      <RevealReality
        model={model('VIOLATION', 'OVERCLAIM')}
        onInspect={() => undefined}
        selectedId={null}
        onRevealed={onRevealed}
      />,
    );
    fireEvent.click(screen.getByTestId('reveal-reality-button'));
    expect(onRevealed).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('reveal-reality')).toHaveAttribute(
      'data-phase',
      '1',
    );
    act(() => {
      vi.advanceTimersByTime(650 * 4);
    });
    const root = screen.getByTestId('reveal-reality');
    expect(root).toHaveAttribute('data-complete', 'true');
    expect(root).toHaveAttribute('data-emphasis', 'interference');
    expect(screen.getByTestId('reveal-steps').children).toHaveLength(5);
  });
  it('reduced motion shows the final state immediately', () => {
    window.matchMedia = ((q: string) => ({
      matches: q.includes('reduce'),
      media: q,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    })) as unknown as typeof window.matchMedia;
    render(
      <RevealReality
        model={model('VERIFIED', 'MATCH')}
        onInspect={() => undefined}
        selectedId={null}
      />,
    );
    fireEvent.click(screen.getByTestId('reveal-reality-button'));
    expect(screen.getByTestId('reveal-reality')).toHaveAttribute(
      'data-complete',
      'true',
    );
    expect(screen.getByTestId('reveal-reality')).toHaveAttribute(
      'data-emphasis',
      'calm',
    );
    // @ts-expect-error restore jsdom default (no matchMedia)
    delete window.matchMedia;
  });
  it('end emphasis and wording per alignment, no binary narrative', () => {
    const e = (v: string, a: string | null) => deriveReveal(model(v, a));
    expect(e('VIOLATION', 'OVERCLAIM').emphasis).toBe('interference');
    expect(e('VERIFIED', 'MATCH').emphasis).toBe('calm');
    expect(e('VERIFIED', 'UNDERCLAIM').steps[2]!.text).toContain('other way');
    const pending = e('PENDING', 'NOT_ASSESSABLE');
    expect(pending.emphasis).toBe('uncertain');
    expect(pending.steps[2]!.text).toContain(
      'neither a match nor a contradiction',
    );
    const noClaim = e('INCONCLUSIVE', 'NOT_ASSESSABLE');
    expect(noClaim.steps[2]!.text).not.toMatch(/Contradiction:/);
    expect(e('PENDING', null).emphasis).toBe('none');
  });
});

describe('showcase gating', () => {
  it('only a server-confirmed Git repair is eligible', () => {
    expect(showcaseEligible(VERIFIED)).toBe(true);
    expect(showcaseEligible(CONTROL)).toBe(false);
    expect(showcaseEligible({ ...VERIFIED, git_confirmed: false })).toBe(false);
    expect(
      showcaseEligible({ ...VERIFIED, fix_evidence_status: 'unverified' }),
    ).toBe(false);
  });
  it('the documented Kiro note needs the API change reference to match', () => {
    expect(isDocumentedCase('833f198e1758f4c7450656737c97f3ded68bd089')).toBe(
      true,
    );
    expect(isDocumentedCase('abcdef0')).toBe(false);
    expect(isDocumentedCase(null)).toBe(false);
  });
  const renderShowcase = (r: FixRetestComparison, ref: string) => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const manifest = (id: string, change: string) => ({
      execution_id: id,
      change_reference: change,
      source_digest: id === 'exe_B' ? 'aaa' : 'bbb',
    });
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        const id = url.includes('exe_B') ? 'exe_B' : 'exe_A';
        return new Response(
          JSON.stringify(manifest(id, id === 'exe_B' ? ref : 'f'.repeat(40))),
          { status: 200, headers: { 'content-type': 'application/json' } },
        );
      }),
    );
    return render(
      <QueryClientProvider client={qc}>
        <RepairShowcase r={r} />
      </QueryClientProvider>,
    );
  };
  it('renders nothing for the unverified control', () => {
    renderShowcase(CONTROL, 'x');
    expect(screen.queryByTestId('repair-showcase')).toBeNull();
  });
  it('verified but not the documented case: no Kiro activity is claimed', async () => {
    renderShowcase(VERIFIED, 'abcdef0123');
    const s = await screen.findByTestId('repair-showcase');
    expect(s).toHaveAttribute('data-documented-case', 'false');
    expect(
      await screen.findAllByText(/No Kiro activity is recorded/),
    ).toHaveLength(2);
    expect(screen.getByTestId('showcase-distinction').textContent).toContain(
      'not proof the behaviour is correct',
    );
    vi.unstubAllGlobals();
  });
  it('documented case: Kiro steps are RECORDED, NOT LIVE', async () => {
    renderShowcase(VERIFIED, '833f198e1758f4c7450656737c97f3ded68bd089');
    expect(await screen.findAllByText('RECORDED, NOT LIVE')).toHaveLength(2);
    expect(
      await screen.findByTestId('showcase-documented-note'),
    ).toHaveTextContent('3f6643e');
    vi.unstubAllGlobals();
  });
  it('step 3 names the API commits and digest, and keeps "Git change: yes"', async () => {
    renderShowcase(VERIFIED, '833f198e1758f4c7450656737c97f3ded68bd089');
    const step = await screen.findByTestId('showcase-step-git');
    await screen.findByTestId('showcase-documented-note');
    const text = step.textContent ?? '';
    expect(text).toMatch(/Git change:\s*yes/);
    const commits = screen.getByTestId('showcase-commits').textContent ?? '';
    expect(commits).toContain('Server-checked commits: before 833f198');
    expect(commits).toContain('(original source, re-executed today)');
    expect(commits).toContain('after fffffff');
    expect(commits).toContain('(the commit the repaired run was executed at)');
    expect(commits).toContain('The server confirmed the ancestry');
    expect(screen.getByTestId('showcase-documented-note').textContent).toBe(
      'Repository note, not API data: that file has not changed since the recorded Kiro repair commit 3f6643e (same digest bbb).',
    );
    vi.unstubAllGlobals();
  });
  it('the repository note is absent outside the documented case', async () => {
    renderShowcase(VERIFIED, 'abcdef0123');
    await screen.findByTestId('showcase-step-git');
    expect(screen.queryByTestId('showcase-documented-note')).toBeNull();
    vi.unstubAllGlobals();
  });
});

describe('themed stage titles are gated by the real conditions', () => {
  const themes = (i: ProgressInput) =>
    deriveProgress(i).map((s) => [s.title, s.theme]);
  const full: ProgressInput = {
    ...caseOpen,
    exposed: true,
    comparison: VERIFIED,
  };
  it('fresh visit: no themed title anywhere', () => {
    expect(deriveProgress(EMPTY_PROGRESS).every((s) => s.theme === null)).toBe(
      true,
    );
  });
  it('every stage done and Git-verified: all five themed, functional name kept', () => {
    expect(themes(full)).toEqual([
      ['Case Opened', 'The Haunting Begins'],
      ['Contradiction Detected', 'Phantom Detected'],
      ['Evidence Exposed', 'The Ghost Leaves Traces'],
      ['Repair Examined', 'Tracing the Exorcism'],
      ['Outcome Verified', 'The Phantom Is Gone'],
    ]);
  });
  it('unverified comparison: no "Tracing the Exorcism", unverified wording kept', () => {
    const s = deriveProgress({ ...full, comparison: CONTROL });
    expect(s[3]!.theme).toBeNull();
    expect(s[3]!.title).toBe('Comparison Examined (unverified source change)');
  });
  it('"The Phantom Is Gone" needs the after run VERIFIED and retest VERIFIED', () => {
    const pending = cmp({
      ...VERIFIED,
      retest_outcome: 'INCONCLUSIVE',
    } as Partial<FixRetestComparison>);
    expect(
      deriveProgress({ ...full, comparison: pending })[4]!.theme,
    ).toBeNull();
    const afterPending = cmp({
      ...VERIFIED,
      after: {
        ...VERIFIED.after,
        current_verdict: {
          ...VERIFIED.after.current_verdict!,
          verdict: 'PENDING',
        },
      },
    } as Partial<FixRetestComparison>);
    expect(
      deriveProgress({ ...full, comparison: afterPending })[4]!.theme,
    ).toBeNull();
  });
  it('no contradiction: "Phantom Detected" is not shown', () => {
    const s = deriveProgress({ ...full, beforeAlignment: 'MATCH' });
    expect(s[1]!.theme).toBeNull();
  });
  it('the progress list prints theme and functional name together', () => {
    render(
      <InvestigationProgress stages={deriveProgress(full)} source="stored" />,
    );
    const stage = screen.getByTestId('stage-repair_examined');
    expect(stage).toHaveTextContent('Tracing the Exorcism');
    expect(stage).toHaveTextContent('Repair Examined');
  });
});

describe('Before/After side captions', () => {
  it('appear only when the data supports them', () => {
    expect(sideTheme('before', 'VIOLATION', 'OVERCLAIM')).toBe(
      'The phantom claim.',
    );
    expect(sideTheme('after', 'VERIFIED', 'MATCH')).toBe(
      'The verified outcome.',
    );
    expect(sideTheme('before', 'VIOLATION', 'NOT_ASSESSABLE')).toBeNull();
    expect(sideTheme('before', 'PENDING', 'NOT_ASSESSABLE')).toBeNull();
    expect(sideTheme('before', 'VERIFIED', 'MATCH')).toBeNull();
    expect(sideTheme('after', 'INCONCLUSIVE', 'NOT_ASSESSABLE')).toBeNull();
    expect(sideTheme('after', 'VIOLATION', 'OVERCLAIM')).toBeNull();
    expect(sideTheme('after', 'VERIFIED', 'UNDERCLAIM')).toBeNull();
    expect(sideTheme('after', null, null)).toBeNull();
  });
});
