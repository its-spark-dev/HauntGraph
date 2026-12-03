/**
 * Plain-language wording for stored evidence (usability polish).
 *
 * Every sentence here is assembled from fields the API returned: the verdict,
 * the claim alignment, the claim's reported status, tool invocation outcomes,
 * observation types and the contract condition's observable source. Nothing
 * is a canned sample result: when a field is absent the sentence says less.
 * The closed vocabularies (VERIFIED, OVERCLAIM, ...) are always printed
 * verbatim next to the plain wording and are never replaced by it.
 */
import { asAlignment, asVerdict } from '../api/guards';
import type {
  ClaimView,
  EvidenceView,
  GraphNode,
  GraphView,
  ObservationView,
  TimelineEvent,
  ToolInvocationView,
  VerdictView,
} from '../api/types';
import type { ClaimAlignment, Verdict } from '../domain/types';
import { reportedText } from './spectral/deriveSpectral';

const words = (s: string): string => s.replace(/_/g, ' ');

export const ALIGNMENT_MEANING: Record<ClaimAlignment, string> = {
  OVERCLAIM: 'the agent claimed more than the evidence supports.',
  UNDERCLAIM: 'the agent claimed less than the evidence shows.',
  MATCH: 'the claim and the independent result agree.',
  NOT_ASSESSABLE:
    'there is not enough settled evidence, or no usable claim, to compare.',
};

export const VERDICT_MEANING: Record<Verdict, string> = {
  VERIFIED: 'Independent evidence confirms the required outcome.',
  VIOLATION: 'Independent evidence contradicts the required outcome.',
  PENDING:
    'Still waiting: the observation window is open. This is neither a pass nor a failure.',
  INCONCLUSIVE:
    'Not enough independent evidence to decide. Missing evidence is not treated as a failure.',
};

/**
 * One-line investigation messages, each tied to ONE stored state. They are
 * shown only when the stored alignment or verdict is exactly that state; the
 * closed-set names stay printed verbatim elsewhere.
 */
export const ALIGNMENT_STATE_MESSAGE: Record<ClaimAlignment, string> = {
  OVERCLAIM: 'A phantom success has been exposed.',
  MATCH: 'No phantom detected. The claim matches the evidence.',
  UNDERCLAIM: 'The agent reported less than the evidence shows.',
  NOT_ASSESSABLE: 'The claim cannot be compared with the evidence yet.',
};

export const VERDICT_STATE_MESSAGE: Record<Verdict, string> = {
  VERIFIED: 'The independent witness confirmed the required outcome.',
  VIOLATION: 'The independent witness found a broken outcome.',
  PENDING: 'The investigation is still gathering evidence.',
  INCONCLUSIVE: 'The available evidence cannot establish a verdict.',
};

/** The state messages for a stored verdict and alignment (null when absent). */
export function stateMessages(
  verdict: Verdict | null,
  alignment: ClaimAlignment | null,
): { alignment: string | null; verdict: string | null } {
  return {
    alignment: alignment ? ALIGNMENT_STATE_MESSAGE[alignment] : null,
    verdict: verdict ? VERDICT_STATE_MESSAGE[verdict] : null,
  };
}

export const PHANTOM_SUCCESS_TEXT =
  'Phantom Success: a success report that independent verification contradicts.';

/** One tool attempt in plain words, e.g. "Agent called persist_report (attempt 1): rolled back". */
export function toolPhrase(t: {
  tool_name: string;
  attempt_number: number;
  outcome: string;
}): string {
  return `Agent called ${t.tool_name} (attempt ${t.attempt_number}): ${words(t.outcome)}`;
}

/** One independent check in plain words, from the stored observation type. */
export function observationPhrase(type: string): string {
  switch (type) {
    case 'positive':
      return 'Independent check: committed row found';
    case 'provisional_negative':
      return 'Independent check: no committed row yet (provisional)';
    case 'authoritative_negative':
      return 'Independent check: no committed row (authoritative)';
    case 'checker_error':
      return 'Independent check: the checker could not read the result (error)';
    default:
      return `Independent check: ${words(type)}`;
  }
}

/** The attempts of one run in order, e.g. "attempt 1 rolled back, attempt 2 committed". */
export function attemptsPhrase(tools: readonly ToolInvocationView[]): string {
  if (tools.length === 0) return 'no tool attempt was recorded';
  const sorted = [...tools].sort((a, b) => a.attempt_number - b.attempt_number);
  const parts = sorted.map(
    (t) => `attempt ${t.attempt_number} ${words(t.outcome)}`,
  );
  const noRetry = sorted.length === 1 && sorted[0].outcome !== 'committed';
  return `${parts.join(', ')}${noRetry ? ', no retry recorded' : ''}`;
}

/** Latest independent check by ingestion order: the one that settled the result. */
export function lastObservation(
  observations: readonly ObservationView[],
): ObservationView | null {
  if (observations.length === 0) return null;
  return [...observations].sort((a, b) => a.ingestion_seq - b.ingestion_seq)[
    observations.length - 1
  ];
}

/** `observable_source` of the first contract condition node, if the graph has one. */
function observableSource(graph?: GraphView): string | null {
  const c = graph?.nodes.find((n) => n.kind === 'contract_condition');
  const s = c?.data['observable_source'];
  return typeof s === 'string' ? s : null;
}

export interface ResultExplanation {
  /** The one-sentence "what happened". */
  headline: string;
  /** "OVERCLAIM: the agent claimed more than ...", or null without an alignment. */
  alignmentLine: string | null;
  verdictLine: string | null;
  /** Set only for OVERCLAIM, the Phantom_Success alignment. */
  phantomLine: string | null;
  /** Supporting facts from tool invocations and observations. */
  facts: string[];
}

export function explainResult(
  verdict: VerdictView,
  evidence: EvidenceView,
  graph?: GraphView,
): ResultExplanation {
  const v = asVerdict(verdict.current_verdict?.verdict);
  const a = asAlignment(verdict.current_alignment?.alignment);
  const claim: ClaimView | undefined = evidence.claims[0];
  const claimed = claim ? reportedText(claim.reported_status) : null;
  const facts: string[] = [];
  const tools = [...evidence.tool_invocations].sort(
    (x, y) => x.attempt_number - y.attempt_number,
  );
  if (tools.length > 0) {
    facts.push(`Tool ${tools[0].tool_name}: ${attemptsPhrase(tools)}.`);
  }
  const obs = [...evidence.observations].sort(
    (x, y) => x.ingestion_seq - y.ingestion_seq,
  );
  for (const o of obs) facts.push(`${observationPhrase(o.observation_type)}.`);

  const source = observableSource(graph);
  const settled = lastObservation(evidence.observations);
  const negative = settled?.observation_type === 'authoritative_negative';
  let headline: string;
  if (!v || !a || !claimed) {
    headline = !claimed
      ? 'No claim has been recorded for this run, so nothing can be compared yet.'
      : 'No verdict has been recorded for this run yet.';
  } else if (a === 'OVERCLAIM') {
    const found = negative
      ? `no committed row${source?.startsWith('report_db') ? ' in the report database' : ''}`
      : `${v} (${VERDICT_MEANING[v].toLowerCase().replace(/\.$/, '')})`;
    headline = `The agent reported ${claimed}, but an independent check found ${found}.`;
  } else if (a === 'UNDERCLAIM') {
    headline = `The agent reported ${claimed}, but independent evidence shows ${v}: more was achieved than reported.`;
  } else if (a === 'MATCH') {
    headline = `The agent reported ${claimed}, and independent evidence agrees (${v}).`;
  } else {
    headline = `The agent reported ${claimed}, but it cannot be compared with the evidence yet (${v}).`;
  }
  return {
    headline,
    alignmentLine: a ? `${a}: ${ALIGNMENT_MEANING[a]}` : null,
    verdictLine: v ? `${v}: ${VERDICT_MEANING[v]}` : null,
    phantomLine: a === 'OVERCLAIM' ? PHANTOM_SUCCESS_TEXT : null,
    facts,
  };
}

/** Plain kind names used on graph nodes. The stored kind remains the aria name. */
export const PLAIN_KIND: Record<GraphNode['kind'], string> = {
  execution: 'Run',
  manifest: 'Run record',
  contract_condition: 'Requirement',
  claim: 'Agent report (untrusted)',
  tool_invocation: 'Agent tool call',
  observation: 'Independent check',
  finding: 'Finding',
  verdict: 'Verdict',
  alignment: 'Claim vs evidence',
};

const str = (d: Record<string, unknown>, k: string): string =>
  typeof d[k] === 'string' ? (d[k] as string) : '';

/** Short plain title for a graph node or timeline event, from its stored data. */
export function plainTitle(
  kind: GraphNode['kind'],
  data: Record<string, unknown>,
  fallback: string,
): string {
  switch (kind) {
    case 'claim':
      return `Agent reported ${reportedText(str(data, 'reported_status'))}`;
    case 'tool_invocation':
      return toolPhrase({
        tool_name: str(data, 'tool_name'),
        attempt_number: Number(data['attempt_number']),
        outcome: str(data, 'outcome'),
      }).replace(/^Agent called /, 'Called ');
    case 'observation':
      return observationPhrase(str(data, 'observation_type')).replace(
        /^Independent check: /,
        '',
      );
    case 'verdict':
      return `Verdict: ${str(data, 'verdict')}`;
    case 'alignment':
      return `Alignment: ${str(data, 'alignment')}`;
    default:
      return fallback;
  }
}

/** Default timeline label for an event; the stored label stays in the row detail. */
export function humanEventLabel(e: TimelineEvent): string {
  const d = e.data;
  switch (e.kind) {
    case 'claim':
      return `Agent reported ${reportedText(str(d, 'reported_status'))} (self-reported)`;
    case 'tool_invocation':
      return toolPhrase({
        tool_name: str(d, 'tool_name'),
        attempt_number: Number(d['attempt_number']),
        outcome: str(d, 'outcome'),
      }).replace(': ', ' — ');
    case 'observation': {
      const status = str(d, 'status');
      return `${observationPhrase(str(d, 'observation_type'))}${status && status !== 'active' ? ` [${words(status)}]` : ''}`;
    }
    case 'finding':
      return `Finding recorded (${words(str(d, 'kind'))})`;
    case 'verdict':
      return `Verdict evaluated: ${str(d, 'verdict')}`;
    case 'alignment':
      return `Claim alignment recorded: ${str(d, 'alignment')}`;
    case 'manifest':
      return `Run manifest recorded (${str(d, 'implementation_version_label') || 'unlabeled'})`;
    case 'execution':
      return `Run started (${str(d, 'scenario') || 'scenario'})`;
    case 'contract_condition':
      return `Requirement declared: ${str(d, 'observable_source') || 'condition'}`;
    default:
      return e.label;
  }
}
