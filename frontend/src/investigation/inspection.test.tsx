import { fireEvent, render, screen, within } from '@testing-library/react';
import { createRef } from 'react';
import { describe, expect, it, vi } from 'vitest';
import type {
  EventsView,
  EvidenceView,
  GraphView,
  ObservationView,
  TimelineEvent,
  VerdictView,
} from '../api/types';
import { EventTimeline } from './EventTimeline';
import { EvidenceInspector } from './EvidenceInspector';
import { indexEvidence } from './evidenceIndex';

/**
 * The real Fault_Lab scenario never produces a late capture, an untrusted
 * timestamp or a superseded observation, so those timeline events are
 * stored-shape GET /executions/{id}/events responses written by hand here.
 * The real-backend ordering and inspection checks are in
 * e2e/inspection_and_timeline.spec.ts.
 */
const flags = (o: Partial<TimelineEvent['flags']> = {}) => ({
  late_capture: false,
  superseded: false,
  untrusted_timestamp: false,
  ...o,
});
const ev = (over: Partial<TimelineEvent>): TimelineEvent => ({
  record_id: 'obs_A',
  kind: 'observation',
  evidence_role: 'independent_observation',
  label: 'authoritative_negative (active)',
  logical_time: '2025-01-01T12:00:00Z',
  time_basis: 'capture_ts',
  ingestion_seq: 1,
  flags: flags(),
  data: {},
  ...over,
});
const view = (events: TimelineEvent[]): EventsView => ({
  execution_id: 'exe_T',
  events,
  current: { verdict_record_id: null, alignment_record_id: null },
  ordering: {
    primary: 'logical_time',
    tie_break: 'record_id (ULID)',
    wall_clock_used: false,
  },
});

describe('EventTimeline', () => {
  // Deliberately NOT sorted by time: the component must keep the server order.
  const events = [
    ev({
      record_id: 'obs_LATE',
      logical_time: '2025-01-01T12:00:09Z',
      flags: flags({ late_capture: true }),
    }),
    ev({
      record_id: 'obs_UNTRUSTED',
      logical_time: '2025-01-01T12:00:01Z',
      flags: flags({ untrusted_timestamp: true }),
    }),
    ev({
      record_id: 'obs_OLD',
      logical_time: '2025-01-01T12:00:02Z',
      flags: flags({ superseded: true }),
    }),
    ev({
      record_id: 'vdt_1',
      kind: 'verdict',
      evidence_role: 'derived_verdict',
      label: 'verdict: VIOLATION',
      logical_time: '2025-01-01T12:00:05Z',
      time_basis: 'evaluation_time',
      ingestion_seq: null,
      is_current: false,
      data: { verdict: 'VIOLATION' },
    }),
  ];

  it('keeps the server order and flags late, untrusted, superseded and historical events with text and a glyph', () => {
    render(
      <EventTimeline
        events={view(events)}
        selectedId={null}
        onSelect={() => undefined}
      />,
    );
    const rows = screen.getAllByRole('listitem');
    expect(rows.map((r) => r.getAttribute('data-record-id'))).toEqual([
      'obs_LATE',
      'obs_UNTRUSTED',
      'obs_OLD',
      'vdt_1',
    ]);
    const flagOf = (i: number, flag: string) => {
      const el = rows[i].querySelector(`[data-flag="${flag}"]`);
      expect(el, `${flag} flag on row ${i}`).not.toBeNull();
      expect(el?.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
      return el as HTMLElement;
    };
    expect(flagOf(0, 'late')).toHaveTextContent(/Late capture/);
    expect(flagOf(1, 'untrusted')).toHaveTextContent(/Untrusted timestamp/);
    expect(flagOf(2, 'superseded')).toHaveTextContent(/Superseded/);
    expect(flagOf(3, 'historical')).toHaveTextContent(/Historical/);
    expect(rows[0].querySelector('[data-flag="untrusted"]')).toBeNull();
  });

  it('says which stored time field each row uses', () => {
    render(
      <EventTimeline
        events={view(events)}
        selectedId={null}
        onSelect={() => undefined}
      />,
    );
    const rows = screen.getAllByRole('listitem');
    expect(rows[0]).toHaveTextContent('captured (capture_ts)');
    expect(rows[3]).toHaveTextContent('evaluated (evaluation_time)');
    expect(rows[3]).not.toHaveTextContent('captured (capture_ts)');
  });

  it('selects with click, marks the selected row, and shows an empty state', () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <EventTimeline
        events={view(events)}
        selectedId="obs_OLD"
        onSelect={onSelect}
      />,
    );
    const current = screen
      .getAllByRole('listitem')
      .filter((r) => r.getAttribute('aria-current') === 'true');
    expect(current.map((r) => r.getAttribute('data-record-id'))).toEqual([
      'obs_OLD',
    ]);
    fireEvent.click(
      within(screen.getAllByRole('listitem')[1]).getAllByRole('button')[0],
    );
    expect(onSelect).toHaveBeenCalledWith('obs_UNTRUSTED');
    rerender(
      <EventTimeline events={view([])} selectedId={null} onSelect={onSelect} />,
    );
    expect(screen.getByTestId('timeline-empty')).toHaveTextContent(
      'No events were recorded.',
    );
  });
});

const EXE = 'exe_T';
const obs = (over: Partial<ObservationView>): ObservationView => ({
  id: 'obs_1',
  execution_id: EXE,
  condition_id: 'cnd_1',
  source: 'independent_checker',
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
    producer_id: 'independent_checker',
    source_of_truth_id: 'db-identity',
    snapshot_id: 'snap-digest',
    condition_binding: 'bind-digest',
    verified: true,
  },
  ...over,
});
const evidence: EvidenceView = {
  execution_id: EXE,
  is_fixture: true,
  claims: [
    {
      id: 'clm_1',
      execution_id: EXE,
      reported_status: 'success',
      detail: {},
      capture_ts: '2025-01-01T12:00:00Z',
      ingestion_seq: 2,
      trust: 'untrusted_self_report',
    },
  ],
  tool_invocations: [],
  observations: [
    obs({}),
    obs({
      id: 'obs_2',
      observation_type: 'provisional_negative',
      provenance: { ...obs({}).provenance, verified: false },
    }),
  ],
  findings: [
    {
      id: 'fnd_1',
      execution_id: EXE,
      kind: 'support',
      classification: 'Deterministic_Finding',
      condition_id: 'cnd_1',
      observation_ids: ['obs_1', 'obs_2', 'obs_GONE'],
      note: 'condition evaluated VIOLATION',
    },
    {
      id: 'fnd_gap',
      execution_id: EXE,
      kind: 'evidence_gap',
      classification: 'Unknown',
      condition_id: 'cnd_1',
      observation_ids: [],
      note: 'no decisive observation',
    },
  ],
};
const graph: GraphView = {
  execution_id: EXE,
  nodes: [
    {
      id: 'cnd_1',
      kind: 'contract_condition',
      label: 'report_db',
      evidence_role: 'source',
      data: {
        observable_source: 'report_db',
        predicate_operator: 'row_exists',
        observation_window_ms: 5000,
        required: true,
      },
    },
  ],
  edges: [],
  current: { verdict_record_id: null, alignment_record_id: null },
};
const verdict: VerdictView | undefined = undefined;
const index = indexEvidence(evidence, verdict, undefined, undefined, graph);

function renderInspector(
  selectedId: string | null,
  extra: {
    canReturn?: boolean;
    onReturn?: () => void;
    onSelect?: (id: string) => void;
  } = {},
) {
  return render(
    <EvidenceInspector
      label="Buggy"
      selectedId={selectedId}
      record={selectedId ? (index.get(selectedId) ?? null) : null}
      index={index}
      manifestId={null}
      onSelect={extra.onSelect ?? (() => undefined)}
      onInspectManifest={() => undefined}
      canReturn={extra.canReturn ?? false}
      onReturn={extra.onReturn ?? (() => undefined)}
      panelRef={createRef<HTMLDivElement>()}
    />,
  );
}

describe('EvidenceInspector', () => {
  it('shows each referenced observation with its classification label beside it, plus the condition', () => {
    renderInspector('fnd_1');
    const cards = screen.getAllByTestId('inspector-observation');
    expect(cards.map((c) => c.getAttribute('data-record-id'))).toEqual([
      'obs_1',
      'obs_2',
    ]);
    for (const card of cards) {
      const head = within(card).getByTestId('inspector-evidence-head');
      expect(head).toHaveTextContent('Recorded fact');
      expect(head).toHaveTextContent(
        /authoritative negative|provisional negative/i,
      );
    }
    expect(screen.getByTestId('inspector-condition')).toHaveTextContent(
      'report_db',
    );
    // Provenance in words, verified true and false.
    expect(cards[0]).toHaveTextContent('Verified');
    expect(cards[0]).toHaveTextContent('true');
    expect(within(cards[1]).getByTestId('provenance-words')).toHaveTextContent(
      'verified: false',
    );
    expect(cards[0]).toHaveTextContent('Ingestion sequence');
    expect(cards[0]).toHaveTextContent('2025-01-01T12:00:05Z');
  });

  it('names a referenced observation that is not stored instead of inventing it', () => {
    renderInspector('fnd_1');
    expect(screen.getByTestId('inspector-missing-ref')).toHaveTextContent(
      'obs_GONE',
    );
  });

  it('states that an evidence-gap finding references zero observations', () => {
    renderInspector('fnd_gap');
    expect(screen.getByTestId('inspector-no-observations')).toHaveTextContent(
      'zero observations',
    );
    expect(screen.queryAllByTestId('inspector-observation')).toHaveLength(0);
  });

  it('shows an explicit message for an id that is not in the index', () => {
    renderInspector('obs_NOPE');
    expect(screen.getByTestId('inspector-missing')).toHaveTextContent(
      'obs_NOPE',
    );
  });

  it('labels a claim as untrusted self-report and an observation as independent', () => {
    const { unmount } = renderInspector('clm_1');
    expect(screen.getByTestId('inspector-trust')).toHaveTextContent(
      /Untrusted self-report/,
    );
    unmount();
    renderInspector('obs_1');
    expect(screen.getByTestId('inspector-trust')).toHaveTextContent(
      /Independent observation/,
    );
    expect(screen.getByTestId('inspector-cited-by')).toHaveTextContent(
      'Inspect finding',
    );
  });

  it('never renders verification material', () => {
    renderInspector('fnd_1');
    const text = screen.getByTestId('inspector').textContent ?? '';
    expect(text).not.toMatch(/\b(hmac|mac|secret|signing|key)\b/i);
  });

  it('Escape and the Back button call onReturn only when there is a control to return to', () => {
    const onReturn = vi.fn();
    const { unmount } = renderInspector('obs_1', {
      canReturn: false,
      onReturn,
    });
    fireEvent.keyDown(screen.getByTestId('inspector'), { key: 'Escape' });
    expect(onReturn).not.toHaveBeenCalled();
    expect(screen.queryByTestId('inspector-return')).toBeNull();
    unmount();
    renderInspector('obs_1', { canReturn: true, onReturn });
    fireEvent.keyDown(screen.getByTestId('inspector'), { key: 'Escape' });
    fireEvent.click(screen.getByTestId('inspector-return'));
    expect(onReturn).toHaveBeenCalledTimes(2);
  });
});
