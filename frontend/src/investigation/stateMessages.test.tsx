import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { EvidenceView, VerdictView } from '../api/types';
import {
  ALIGNMENT_STATE_MESSAGE,
  VERDICT_STATE_MESSAGE,
  stateMessages,
} from './humanize';
import { ResultSummary } from './ResultSummary';

/**
 * Each investigation message appears only for its own stored state. The
 * responses are hand-built in the stored shape (the real run is covered by
 * e2e/usability.spec.ts and e2e/three_minute_arc.spec.ts).
 */
const EXE = 'exe_T';
const evidence = (status: string): EvidenceView => ({
  execution_id: EXE,
  is_fixture: true,
  claims: [
    {
      id: 'clm_T',
      execution_id: EXE,
      reported_status: status,
      detail: {},
      capture_ts: '2025-01-01T12:00:00Z',
      ingestion_seq: 1,
    },
  ],
  tool_invocations: [],
  observations: [],
  findings: [],
});
const stored = (v: string | null, a: string | null): VerdictView => ({
  execution_id: EXE,
  current_verdict: v
    ? {
        id: 'vdt_T',
        verdict: v,
        per_condition: {},
        evaluation_time: 't',
        seq_cutoff: 1,
        recorded_at: 't',
      }
    : null,
  current_alignment: a ? { id: 'aln_T', alignment: a, recorded_at: 't' } : null,
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
});

const ALL = [
  ...Object.values(ALIGNMENT_STATE_MESSAGE),
  ...Object.values(VERDICT_STATE_MESSAGE),
];

const CASES: ReadonlyArray<{
  name: string;
  claim: string;
  verdict: string;
  alignment: string;
  expected: readonly string[];
}> = [
  {
    name: 'VIOLATION + OVERCLAIM',
    claim: 'success',
    verdict: 'VIOLATION',
    alignment: 'OVERCLAIM',
    expected: [
      'A phantom success has been exposed.',
      'The independent witness found a broken outcome.',
    ],
  },
  {
    name: 'VERIFIED + MATCH',
    claim: 'success',
    verdict: 'VERIFIED',
    alignment: 'MATCH',
    expected: [
      'No phantom detected. The claim matches the evidence.',
      'The independent witness confirmed the required outcome.',
    ],
  },
  {
    name: 'VERIFIED + UNDERCLAIM',
    claim: 'failure',
    verdict: 'VERIFIED',
    alignment: 'UNDERCLAIM',
    expected: [
      'The agent reported less than the evidence shows.',
      'The independent witness confirmed the required outcome.',
    ],
  },
  {
    name: 'PENDING + NOT_ASSESSABLE',
    claim: 'success',
    verdict: 'PENDING',
    alignment: 'NOT_ASSESSABLE',
    expected: [
      'The claim cannot be compared with the evidence yet.',
      'The investigation is still gathering evidence.',
    ],
  },
  {
    name: 'INCONCLUSIVE + NOT_ASSESSABLE',
    claim: 'success',
    verdict: 'INCONCLUSIVE',
    alignment: 'NOT_ASSESSABLE',
    expected: [
      'The claim cannot be compared with the evidence yet.',
      'The available evidence cannot establish a verdict.',
    ],
  },
];

describe('state messages follow the stored state only', () => {
  it.each(CASES)('$name', ({ claim, verdict, alignment, expected }) => {
    const { container } = render(
      <ResultSummary
        label="Run"
        verdict={stored(verdict, alignment)}
        evidence={evidence(claim)}
      />,
    );
    const text = container.querySelector('.rs__state')?.textContent ?? '';
    for (const m of expected) expect(text).toContain(m);
    // No message belonging to any other state is rendered.
    for (const m of ALL.filter((x) => !expected.includes(x))) {
      expect(text).not.toContain(m);
      expect(container.textContent ?? '').not.toContain(m);
    }
    expect(screen.getByTestId('state-message-alignment')).toBeTruthy();
    expect(screen.getByTestId('state-message-verdict')).toBeTruthy();
  });

  it('shows only the verdict message when no alignment is stored', () => {
    const { container } = render(
      <ResultSummary
        label="Run"
        verdict={stored('PENDING', null)}
        evidence={evidence('success')}
      />,
    );
    expect(screen.queryByTestId('state-message-alignment')).toBeNull();
    expect(screen.getByTestId('state-message-verdict').textContent).toBe(
      'The investigation is still gathering evidence.',
    );
    expect(container.textContent).not.toContain('phantom success');
  });

  it('shows no message without a stored verdict or alignment', () => {
    expect(stateMessages(null, null)).toEqual({
      alignment: null,
      verdict: null,
    });
    const { container } = render(
      <ResultSummary
        label="Run"
        verdict={stored(null, null)}
        evidence={evidence('success')}
      />,
    );
    expect(container.querySelector('.rs__state')).toBeNull();
  });
});
