import { fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import type {
  EvidenceView,
  GraphView,
  ObservationView,
  VerdictView,
} from '../../api/types';
import { deriveSpectral } from './deriveSpectral';
import { SpectralView } from './SpectralView';

/**
 * OVERCLAIM and MATCH have the exact shape the real Fault_Lab scenario stores
 * (compare GET /executions/{id}/verdict, /evidence and /graph). UNDERCLAIM and
 * NOT_ASSESSABLE cannot be produced by the real scenario, so those fixtures are
 * stored-shape API responses, built here by hand. Say so wherever they appear.
 */
const EXE = 'exe_T';
const CND = 'cnd_T';
const obs = (over: Partial<ObservationView>): ObservationView => ({
  id: 'obs_T1',
  execution_id: EXE,
  condition_id: CND,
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
  ...over,
});
function evidence(
  claimStatus: string | null,
  over: Partial<EvidenceView> = {},
): EvidenceView {
  return {
    execution_id: EXE,
    is_fixture: true,
    claims: claimStatus
      ? [
          {
            id: 'clm_T',
            execution_id: EXE,
            reported_status: claimStatus,
            detail: {},
            capture_ts: '2025-01-01T12:00:00Z',
            ingestion_seq: 1,
            trust: 'untrusted_self_report',
          },
        ]
      : [],
    tool_invocations: [
      {
        id: 'tli_T1',
        execution_id: EXE,
        tool_name: 'persist_report',
        attempt_number: 1,
        outcome: 'rolled_back',
        capture_ts: '2025-01-01T12:00:01Z',
        ingestion_seq: 2,
      },
    ],
    observations: [obs({})],
    findings: [
      {
        id: 'fnd_T',
        execution_id: EXE,
        kind: 'support',
        classification: 'Deterministic_Finding',
        condition_id: CND,
        observation_ids: ['obs_T1'],
        note: 'condition evaluated from 1 trusted observation',
      },
    ],
    ...over,
  };
}
function verdict(
  v: string,
  alignment: string | null,
  per: string,
  over: Partial<VerdictView> = {},
): VerdictView {
  return {
    execution_id: EXE,
    current_verdict: {
      id: 'vdt_T',
      verdict: v,
      per_condition: { [CND]: per },
      evaluation_time: '2025-01-01T12:00:05Z',
      seq_cutoff: 4,
      recorded_at: '2025-01-01T12:00:05Z',
    },
    current_alignment: alignment
      ? {
          id: 'aln_T',
          alignment,
          recorded_at: '2025-01-01T12:00:05Z',
        }
      : null,
    evaluation_history: [
      {
        id: 'vdt_T',
        verdict: v,
        per_condition: { [CND]: per },
        evaluation_time: '2025-01-01T12:00:05Z',
        seq_cutoff: 4,
        recorded_at: '2025-01-01T12:00:05Z',
        is_current: true,
      },
    ],
    alignment_history: alignment
      ? [
          {
            id: 'aln_T',
            alignment,
            recorded_at: '2025-01-01T12:00:05Z',
            is_current: true,
          },
        ]
      : [],
    execution_findings: [],
    ...over,
  };
}
const graph: GraphView = {
  execution_id: EXE,
  current: { verdict_record_id: 'vdt_T', alignment_record_id: 'aln_T' },
  nodes: [
    ['exe_T', 'execution', 'source', 'phantom'],
    [CND, 'contract_condition', 'source', 'report_db.rows'],
    ['clm_T', 'claim', 'reported_claim', 'claim: success'],
    ['tli_T1', 'tool_invocation', 'agent_tool_event', 'persist_report #1'],
    ['obs_T1', 'observation', 'independent_observation', 'obs'],
    ['fnd_T', 'finding', 'derived_finding', 'finding: support'],
    ['vdt_T', 'verdict', 'derived_verdict', 'verdict'],
    ['aln_T', 'alignment', 'derived_alignment', 'alignment'],
  ].map(([id, kind, evidence_role, label]) => ({
    id,
    kind,
    evidence_role,
    label,
    data: {},
  })) as GraphView['nodes'],
  edges: [
    ['fnd_T', 'cites', 'obs_T1'],
    ['fnd_T', 'concerns', CND],
    ['obs_T1', 'observes', CND],
    ['vdt_T', 'evaluated', CND],
    ['exe_T', 'recorded_claim', 'clm_T'],
    ['exe_T', 'recorded_alignment', 'aln_T'],
    ['exe_T', 'recorded_observation', 'obs_OTHER'],
  ].map(([source, relation, target]) => ({
    id: `edge:${relation}:${source}->${target}`,
    source,
    target,
    relation,
    basis: 'stored_reference',
    basis_detail: `stored ${relation}`,
  })),
};

function Harness({
  v,
  e,
  g = graph,
  onInspect = () => undefined,
  initiallyOn = true,
}: {
  v: VerdictView;
  e: EvidenceView;
  g?: GraphView;
  onInspect?: (id: string) => void;
  initiallyOn?: boolean;
}) {
  const [on, setOn] = useState(initiallyOn);
  return (
    <SpectralView
      model={deriveSpectral(v, e, g)}
      graph={g}
      active={on}
      onActiveChange={setOn}
      selectedId={null}
      onInspect={onInspect}
      isInspectable={() => true}
    />
  );
}

describe('Spectral_View derivation and the four alignment presentations', () => {
  it('OVERCLAIM (real-scenario shape): evidence-backed mismatch with every record revealed', () => {
    const onInspect = vi.fn();
    const v = verdict('VIOLATION', 'OVERCLAIM', 'VIOLATION');
    const { container } = render(
      <Harness v={v} e={evidence('success')} onInspect={onInspect} />,
    );
    const root = screen.getByTestId('spectral-reveal');
    expect(root).toHaveAttribute('data-presentation', 'mismatch');
    expect(root).toHaveAttribute('data-alignment', 'OVERCLAIM');
    expect(screen.getByTestId('alignment-text')).toHaveTextContent(
      /^OVERCLAIM$/,
    );
    expect(screen.getByTestId('spectral-headline')).toHaveTextContent(
      'Evidence-backed mismatch: OVERCLAIM',
    );
    expect(screen.getByTestId('spectral-claimed')).toHaveTextContent(
      'Claimed SUCCESS',
    );
    // The failing condition is highlighted (outline class + text), not just coloured.
    const unmet = screen.getByTestId('unmet-condition');
    expect(unmet).toHaveAttribute('data-spectral', 'highlight');
    expect(unmet).toHaveClass('hg-fx-highlight');
    expect(unmet).toHaveTextContent('Mismatch condition');
    // Every stored record is listed with its id.
    const ids = screen
      .getAllByTestId('spectral-record')
      .map((r) => r.getAttribute('data-record-id'));
    expect(ids.sort()).toEqual(
      ['aln_T', 'clm_T', 'fnd_T', 'obs_T1', 'tli_T1', 'vdt_T'].sort(),
    );
    // The rolled-back attempt is shown as agent-side context, not proof.
    const tool = screen
      .getAllByTestId('spectral-record')
      .find((r) => r.getAttribute('data-record-id') === 'tli_T1')!;
    expect(tool).toHaveTextContent('Rolled back');
    expect(tool).toHaveAttribute('data-spectral-role', 'agent-side');
    // Observations contradict; the verdict/alignment records are current.
    const o = screen
      .getAllByTestId('spectral-record')
      .find((r) => r.getAttribute('data-record-id') === 'obs_T1')!;
    expect(o).toHaveAttribute('data-spectral-role', 'contradicts');
    expect(o).toHaveTextContent('Authoritative negative');
    expect(container.querySelector('[data-record-id="aln_T"]')).toHaveAttribute(
      'data-current',
      'true',
    );
    // Stored graph edges only.
    const relations = screen
      .getAllByTestId('spectral-relation')
      .map((r) => r.getAttribute('data-edge-id'));
    expect(relations).toContain('edge:cites:fnd_T->obs_T1');
    expect(relations).toContain('edge:recorded_claim:exe_T->clm_T');
    expect(relations.join()).not.toContain('obs_OTHER');
    // Each record is reachable by keyboard-operable buttons that inspect it.
    for (const id of ['clm_T', 'tli_T1', 'obs_T1', 'fnd_T', 'vdt_T', 'aln_T']) {
      const li = container.querySelector(
        `[data-testid="spectral-record"][data-record-id="${id}"]`,
      ) as HTMLElement;
      fireEvent.click(within(li).getByRole('button', { name: /^Inspect/ }));
      expect(onInspect).toHaveBeenLastCalledWith(id);
    }
    // Highlight sets are stored graph ids.
    const m = deriveSpectral(v, evidence('success'), graph);
    expect([...m.highlightNodeIds].sort()).toEqual(
      [
        'aln_T',
        CND,
        'clm_T',
        'exe_T',
        'fnd_T',
        'obs_T1',
        'tli_T1',
        'vdt_T',
      ].sort(),
    );
    expect([...m.highlightEdgeIds]).not.toContain(
      'edge:recorded_observation:exe_T->obs_OTHER',
    );
  });

  it('UNDERCLAIM (stored-shape fixture; the real scenario cannot produce it): mismatch labelled UNDERCLAIM', () => {
    const v = verdict('VERIFIED', 'UNDERCLAIM', 'SATISFIED');
    render(
      <Harness
        v={v}
        e={evidence('failure', {
          observations: [obs({ observation_type: 'positive' })],
        })}
      />,
    );
    expect(screen.getByTestId('spectral-reveal')).toHaveAttribute(
      'data-presentation',
      'mismatch',
    );
    expect(screen.getByTestId('spectral-headline')).toHaveTextContent(
      'Evidence-backed mismatch: UNDERCLAIM',
    );
    expect(screen.getByTestId('spectral-claimed')).toHaveTextContent(
      'Claimed FAILURE',
    );
    // The satisfied condition is the mismatch; its observation "shows more".
    expect(screen.getByTestId('met-condition')).toHaveAttribute(
      'data-spectral',
      'highlight',
    );
    expect(
      screen
        .getAllByTestId('spectral-record')
        .find((r) => r.getAttribute('data-record-id') === 'obs_T1'),
    ).toHaveAttribute('data-spectral-role', 'shows-more');
  });

  it('MATCH (real-scenario shape): "No verified mismatch" and nothing highlighted as a contradiction', () => {
    const v = verdict('VERIFIED', 'MATCH', 'SATISFIED');
    const e = evidence('success', {
      observations: [obs({ observation_type: 'positive' })],
    });
    const { container } = render(<Harness v={v} e={e} />);
    expect(screen.getByTestId('spectral-reveal')).toHaveAttribute(
      'data-presentation',
      'no-mismatch',
    );
    expect(screen.getByTestId('spectral-headline')).toHaveTextContent(
      /^No verified mismatch$/,
    );
    expect(container.querySelector('[data-spectral="highlight"]')).toBeNull();
    expect(container.querySelector('.hg-fx-highlight')).toBeNull();
    expect(container.querySelector('.hg-fx-phantom')).toBeNull();
    expect(screen.queryByText(/Evidence-backed mismatch/)).toBeNull();
    const m = deriveSpectral(v, e, graph);
    expect(m.highlightNodeIds.size).toBe(0);
    expect(m.highlightEdgeIds.size).toBe(0);
    // It still reveals what the agreement rests on.
    expect(
      screen
        .getAllByTestId('spectral-record')
        .find((r) => r.getAttribute('data-record-id') === 'obs_T1'),
    ).toHaveAttribute('data-spectral-role', 'agrees');
  });

  it('NOT_ASSESSABLE (stored-shape fixture; the real scenario cannot produce it): pending, neither match nor contradiction', () => {
    const v = verdict('PENDING', 'NOT_ASSESSABLE', 'PENDING');
    const e = evidence('success', {
      observations: [obs({ observation_type: 'provisional_negative' })],
    });
    const { container } = render(<Harness v={v} e={e} />);
    expect(screen.getByTestId('spectral-reveal')).toHaveAttribute(
      'data-presentation',
      'not-assessable',
    );
    expect(screen.getByTestId('spectral-headline')).toHaveTextContent(
      'Insufficient or pending verification',
    );
    expect(screen.getByTestId('spectral-detail')).toHaveTextContent(
      /observation window is still open/,
    );
    expect(screen.getByTestId('spectral-detail')).toHaveTextContent(
      /neither a confirmed match nor a contradiction/,
    );
    expect(screen.queryByText('No verified mismatch')).toBeNull();
    expect(screen.queryByText(/Evidence-backed mismatch/)).toBeNull();
    expect(container.querySelector('[data-spectral="highlight"]')).toBeNull();
    expect(container.querySelector('.hg-fx-highlight')).toBeNull();
    expect(container.querySelector('.hg-fx-fog')).not.toBeNull();
    // PENDING is shown as pending: never a pass or a failure.
    expect(screen.getByTestId('spectral-verdict')).toHaveTextContent(
      /^PENDING$/,
    );
  });

  it('NOT_ASSESSABLE with no claim at all names that reason and invents no claim', () => {
    const v = verdict('VERIFIED', 'NOT_ASSESSABLE', 'SATISFIED');
    render(<Harness v={v} e={evidence(null)} />);
    expect(screen.getByTestId('spectral-detail')).toHaveTextContent(
      /No claim was recorded/,
    );
    expect(screen.getByText('No claim was recorded.')).toBeVisible();
    expect(screen.queryByTestId('spectral-claimed')).toBeNull();
  });

  it('the three presentations differ in text, shape and border pattern, not only colour', () => {
    const shots = (
      [
        ['VIOLATION', 'OVERCLAIM', 'VIOLATION'],
        ['VERIFIED', 'MATCH', 'SATISFIED'],
        ['PENDING', 'NOT_ASSESSABLE', 'PENDING'],
      ] as const
    ).map(([vv, a, per]) => {
      const { container, unmount } = render(
        <Harness v={verdict(vv, a, per)} e={evidence('success')} />,
      );
      const banner = screen.getByTestId('spectral-banner');
      const out = {
        title: screen.getByTestId('spectral-headline').textContent,
        glyph: banner.querySelector('svg')?.innerHTML,
        bannerClass: banner.className,
        presentation: container
          .querySelector('[data-presentation]')
          ?.getAttribute('data-presentation'),
      };
      unmount();
      return out;
    });
    for (const key of [
      'title',
      'glyph',
      'bannerClass',
      'presentation',
    ] as const) {
      expect(new Set(shots.map((s) => s[key])).size, key).toBe(3);
    }
  });

  it('uses the CURRENT alignment record; a historical OVERCLAIM never drives the view', () => {
    const v = verdict('VERIFIED', 'MATCH', 'SATISFIED', {
      alignment_history: [
        {
          id: 'aln_OLD',
          alignment: 'OVERCLAIM',
          recorded_at: '2025-01-01T11:00:00Z',
          is_current: false,
        },
        {
          id: 'aln_T',
          alignment: 'MATCH',
          recorded_at: '2025-01-01T12:00:05Z',
          is_current: true,
        },
      ],
    });
    render(<Harness v={v} e={evidence('success')} />);
    expect(screen.getByTestId('spectral-reveal')).toHaveAttribute(
      'data-alignment',
      'MATCH',
    );
    const old = screen.getByTestId('spectral-historical');
    expect(old).toHaveAttribute('data-record-id', 'aln_OLD');
    expect(old).toHaveAttribute('data-current', 'false');
    expect(old).toHaveTextContent('Historical (superseded)');
    expect(old).toHaveTextContent('OVERCLAIM');
    expect(screen.queryByText(/Evidence-backed mismatch/)).toBeNull();
  });

  it('the Reveal control is a pressed/unpressed button and hides the lens only', () => {
    render(
      <Harness
        v={verdict('VIOLATION', 'OVERCLAIM', 'VIOLATION')}
        e={evidence('success')}
      />,
    );
    const toggle = screen.getByRole('button', { name: 'Reveal Spectral_View' });
    expect(toggle).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
    expect(screen.queryByTestId('spectral-lens')).toBeNull();
    expect(screen.getByTestId('spectral-hidden')).toBeVisible();
    // The alignment stays stated in text while the lens is hidden.
    expect(screen.getByTestId('alignment-text')).toHaveTextContent('OVERCLAIM');
    fireEvent.click(toggle);
    expect(screen.getByTestId('spectral-lens')).toBeVisible();
  });

  it('with no alignment record it says so and infers nothing', () => {
    render(
      <Harness
        v={verdict('PENDING', null, 'PENDING')}
        e={evidence('success')}
      />,
    );
    const root = screen.getByTestId('spectral-reveal');
    expect(root).toHaveAttribute('data-presentation', 'none');
    expect(root).toHaveTextContent('No alignment has been recorded');
    expect(screen.queryByTestId('spectral-lens')).toBeNull();
  });

  it('without a graph it still lists records and says the graph is loading', () => {
    const v = verdict('VIOLATION', 'OVERCLAIM', 'VIOLATION');
    const m = deriveSpectral(v, evidence('success'), undefined);
    expect(m.relations).toEqual([]);
    expect(m.highlightNodeIds.size).toBe(0);
    expect(m.backing.length).toBe(6);
  });
});
