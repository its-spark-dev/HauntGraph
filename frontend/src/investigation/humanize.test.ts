import { describe, expect, it } from 'vitest';
import type {
  EvidenceView,
  GraphView,
  ObservationView,
  VerdictView,
} from '../api/types';
import { explainResult, attemptsPhrase, humanEventLabel } from './humanize';
import { deriveKeyPath } from './keyPath';
import { deriveSpectral } from './spectral/deriveSpectral';

/** Stored-shape responses, hand built (the real run is covered by e2e/usability.spec.ts). */
const EXE = 'exe_T';
const CND = 'cnd_T';
const observation = (
  id: string,
  type: string,
  seq: number,
): ObservationView => ({
  id,
  execution_id: EXE,
  condition_id: CND,
  source: 'independent_checker',
  observation_type: type,
  classification: 'Recorded_Fact',
  status: 'active',
  is_fixture: true,
  timestamp_trusted: true,
  capture_ts: '2025-01-01T12:00:05Z',
  ingestion_seq: seq,
  ingestion_ts: '2025-01-01T12:00:05Z',
  audit_ts: null,
  payload: { present: false },
  provenance: {
    producer_id: 'p',
    source_of_truth_id: 's',
    snapshot_id: 'n',
    condition_binding: null,
    verified: true,
  },
});
const evidence: EvidenceView = {
  execution_id: EXE,
  is_fixture: true,
  claims: [
    {
      id: 'clm_T',
      execution_id: EXE,
      reported_status: 'success',
      detail: {},
      capture_ts: '2025-01-01T12:00:00Z',
      ingestion_seq: 2,
    },
  ],
  tool_invocations: [
    {
      id: 'tli_T',
      execution_id: EXE,
      tool_name: 'persist_report',
      attempt_number: 1,
      outcome: 'rolled_back',
      capture_ts: '2025-01-01T12:00:00Z',
      ingestion_seq: 1,
    },
  ],
  observations: [
    observation('obs_1', 'provisional_negative', 3),
    observation('obs_2', 'authoritative_negative', 4),
  ],
  findings: [
    {
      id: 'fnd_T',
      execution_id: EXE,
      kind: 'support',
      classification: 'Deterministic_Finding',
      condition_id: CND,
      observation_ids: ['obs_2'],
      note: 'n',
    },
  ],
};
const verdict = (v: string, a: string): VerdictView => ({
  execution_id: EXE,
  current_verdict: {
    id: 'vdt_T',
    verdict: v,
    per_condition: { [CND]: v === 'VIOLATION' ? 'VIOLATION' : 'SATISFIED' },
    evaluation_time: 't',
    seq_cutoff: 4,
    recorded_at: 't',
  },
  current_alignment: { id: 'aln_T', alignment: a, recorded_at: 't' },
  evaluation_history: [],
  alignment_history: [],
  execution_findings: [],
});
const node = (
  id: string,
  kind: GraphView['nodes'][number]['kind'],
  evidence_role: GraphView['nodes'][number]['evidence_role'],
) => ({ id, kind, label: id, evidence_role, data: {} });
const graph: GraphView = {
  execution_id: EXE,
  nodes: [
    node(EXE, 'execution', 'source'),
    node('man_T', 'manifest', 'source'),
    node(CND, 'contract_condition', 'source'),
    node('clm_T', 'claim', 'reported_claim'),
    node('tli_T', 'tool_invocation', 'agent_tool_event'),
    node('obs_1', 'observation', 'independent_observation'),
    node('obs_2', 'observation', 'independent_observation'),
    node('fnd_T', 'finding', 'derived_finding'),
    node('vdt_T', 'verdict', 'derived_verdict'),
    node('aln_T', 'alignment', 'derived_alignment'),
  ],
  edges: [
    {
      id: 'e1',
      source: 'fnd_T',
      target: 'obs_2',
      relation: 'cites',
      basis_detail: 'b',
    },
    {
      id: 'e2',
      source: EXE,
      target: 'clm_T',
      relation: 'recorded_claim',
      basis_detail: 'b',
    },
    {
      id: 'e3',
      source: EXE,
      target: 'man_T',
      relation: 'has_manifest',
      basis_detail: 'b',
    },
  ],
  current: { verdict_record_id: 'vdt_T', alignment_record_id: 'aln_T' },
};

describe('explainResult', () => {
  it('states OVERCLAIM in plain words from the stored records', () => {
    const x = explainResult(verdict('VIOLATION', 'OVERCLAIM'), evidence, graph);
    expect(x.headline).toBe(
      'The agent reported SUCCESS, but an independent check found no committed row.',
    );
    expect(x.alignmentLine).toBe(
      'OVERCLAIM: the agent claimed more than the evidence supports.',
    );
    expect(x.phantomLine).toContain('Phantom Success');
    expect(x.facts).toContain(
      'Tool persist_report: attempt 1 rolled back, no retry recorded.',
    );
  });
  it('does not call a MATCH a phantom success or mention rollbacks that are not stored', () => {
    const ok: EvidenceView = {
      ...evidence,
      tool_invocations: [
        { ...evidence.tool_invocations[0], outcome: 'committed' },
      ],
      observations: [{ ...observation('obs_p', 'positive', 3) }],
    };
    const x = explainResult(verdict('VERIFIED', 'MATCH'), ok, graph);
    expect(x.phantomLine).toBeNull();
    expect(x.headline).toContain('agrees (VERIFIED)');
    expect(x.facts.join(' ')).not.toContain('rolled back');
  });
  it('makes no comparison without a claim', () => {
    const x = explainResult(
      verdict('VIOLATION', 'NOT_ASSESSABLE'),
      { ...evidence, claims: [] },
      graph,
    );
    expect(x.headline).toMatch(/No claim has been recorded/);
  });
});

describe('labels', () => {
  it('describes attempts and timeline events from stored data', () => {
    expect(attemptsPhrase(evidence.tool_invocations)).toBe(
      'attempt 1 rolled back, no retry recorded',
    );
    expect(
      humanEventLabel({
        record_id: 'tli_T',
        kind: 'tool_invocation',
        evidence_role: 'agent_tool_event',
        label: 'x',
        logical_time: 't',
        time_basis: 'capture_ts',
        ingestion_seq: 1,
        flags: {},
        data: {
          tool_name: 'persist_report',
          attempt_number: 1,
          outcome: 'rolled_back',
        },
      }),
    ).toBe('Agent called persist_report (attempt 1) — rolled back');
  });
});

describe('deriveKeyPath', () => {
  it('picks stored nodes and only edges the API returned between them', () => {
    const v = verdict('VIOLATION', 'OVERCLAIM');
    const model = deriveSpectral(v, evidence, graph);
    const key = deriveKeyPath(graph, evidence, model)!;
    const ids = key.graph.nodes.map((n) => n.id);
    expect(ids).toEqual(
      expect.arrayContaining([
        'clm_T',
        'tli_T',
        'obs_2',
        'fnd_T',
        'vdt_T',
        'aln_T',
      ]),
    );
    expect(ids).not.toContain('obs_1'); // not cited by a finding
    expect(ids).not.toContain('man_T');
    const apiEdges = new Set(graph.edges.map((e) => e.id));
    for (const e of key.graph.edges) {
      expect(apiEdges.has(e.id)).toBe(true);
      expect(ids).toContain(e.source);
      expect(ids).toContain(e.target);
    }
    // vdt_T and aln_T have no stored edge here, so none is drawn for them.
    expect(
      key.graph.edges.filter((e) => [e.source, e.target].includes('vdt_T')),
    ).toHaveLength(0);
  });
});
