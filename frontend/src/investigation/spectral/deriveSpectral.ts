/**
 * Spectral_View derivation (Task 16.3, R7.3 to R7.6).
 *
 * A PURE function of the stored `verdict` + `alignment` records, the stored
 * evidence and the stored `/graph` relationships. Nothing here is invented:
 * every record in the model is looked up by its stable id in an API response,
 * and every edge is an edge `/graph` returned (a stored reference).
 *
 * The presentation is chosen from the CURRENT Claim_Alignment record only
 * (the server marks it `is_current`). Historical rows are carried along so the
 * view can label them, but they never drive the presentation.
 */
import { asAlignment, asVerdict } from '../../api/guards';
import type {
  ClaimView,
  EvidenceView,
  FindingView,
  GraphEdge,
  GraphView,
  ObservationView,
  ToolInvocationView,
  VerdictView,
} from '../../api/types';
import type { ClaimAlignment, Verdict } from '../../domain/types';

/** The three distinct Spectral_View presentations (plus "nothing recorded"). */
export type SpectralPresentation =
  | 'mismatch' // OVERCLAIM / UNDERCLAIM
  | 'no-mismatch' // MATCH
  | 'not-assessable' // NOT_ASSESSABLE
  | 'none'; // no current verdict/alignment record

export const PRESENTATION_OF: Record<ClaimAlignment, SpectralPresentation> = {
  OVERCLAIM: 'mismatch',
  UNDERCLAIM: 'mismatch',
  MATCH: 'no-mismatch',
  NOT_ASSESSABLE: 'not-assessable',
};

/** How a backing record relates to the claim/outcome comparison. */
export type BackingRole =
  /** Independent evidence that contradicts what the claim says (OVERCLAIM). */
  | 'contradicts'
  /** Independent evidence that shows more was achieved than claimed (UNDERCLAIM). */
  | 'shows-more'
  /** Evidence on which the claim and the outcome agree (MATCH). */
  | 'agrees'
  /** Evidence that is not decisive yet (NOT_ASSESSABLE). */
  | 'unresolved'
  /** The agent's own report or tool attempts: context, never proof. */
  | 'agent-side'
  /** A record the engine derived (verdict, alignment, finding). */
  | 'derived';

export type BackingKind =
  | 'claim'
  | 'tool_invocation'
  | 'observation'
  | 'finding'
  | 'verdict'
  | 'alignment';

export interface ConditionRow {
  id: string;
  /** Per-condition result as stored (SATISFIED, VIOLATION, PENDING, ...). */
  result: string;
  /** True when this condition is part of the mismatch (the failing one for OVERCLAIM). */
  backsMismatch: boolean;
  /** Stored findings that concern this condition. */
  findingIds: string[];
}

export interface BackingRecord {
  id: string;
  kind: BackingKind;
  role: BackingRole;
  /** Why this record is listed, derived from stored references only. */
  because: string;
  /** Stored record, untouched. */
  record:
    | ClaimView
    | ToolInvocationView
    | ObservationView
    | FindingView
    | { id: string; verdict: string; is_current: boolean }
    | { id: string; alignment: string; is_current: boolean };
  /** For versioned records (verdict, alignment): whether the server marks it current. */
  isCurrent?: boolean;
}

export interface SpectralRelation {
  edge: GraphEdge;
}

export interface HistoryRow {
  id: string;
  value: string;
  isCurrent: boolean;
}

export interface SpectralModel {
  presentation: SpectralPresentation;
  alignment: ClaimAlignment | null;
  verdict: Verdict | null;
  /** Reported status exactly as stored, or null when no claim was recorded. */
  claimedStatus: string | null;
  claim: ClaimView | null;
  verdictRecordId: string | null;
  alignmentRecordId: string | null;
  /** Plain-language reason a NOT_ASSESSABLE alignment cannot be judged. */
  notAssessableReason: string | null;
  conditions: ConditionRow[];
  backing: BackingRecord[];
  /** Stored graph edges between records listed above (never invented). */
  relations: GraphEdge[];
  /** Graph node ids to highlight. Empty unless the presentation is a mismatch. */
  highlightNodeIds: ReadonlySet<string>;
  highlightEdgeIds: ReadonlySet<string>;
  verdictHistory: HistoryRow[];
  alignmentHistory: HistoryRow[];
}

/** Reported status as plain upper-case text; unknown values pass through. */
export function reportedText(status: string): string {
  return status.replace(/_/g, ' ').toUpperCase();
}

const EMPTY: ReadonlySet<string> = new Set();

function notAssessableReason(
  verdict: Verdict | null,
  claim: ClaimView | null,
): string {
  if (verdict === 'PENDING') {
    return 'The observation window is still open, so there is no final outcome to compare the claim with.';
  }
  if (verdict === 'INCONCLUSIVE') {
    return 'The independent evidence is missing, conflicting or unreadable, so no outcome is established.';
  }
  if (!claim) {
    return 'No claim was recorded, so there is nothing to compare with the independent outcome.';
  }
  return 'The recorded claim is missing, unrecognized, not terminal or conflicting, so it cannot be compared with the outcome.';
}

export function deriveSpectral(
  verdict: VerdictView,
  evidence: EvidenceView,
  graph?: GraphView,
): SpectralModel {
  const currentVerdict = verdict.current_verdict;
  const currentAlignment = verdict.current_alignment;
  const alignment = asAlignment(currentAlignment?.alignment);
  const verdictValue = asVerdict(currentVerdict?.verdict);
  const claim = evidence.claims[0] ?? null;
  const history = {
    verdictHistory: verdict.evaluation_history.map((h) => ({
      id: h.id,
      value: h.verdict,
      isCurrent: h.is_current,
    })),
    alignmentHistory: verdict.alignment_history.map((h) => ({
      id: h.id,
      value: h.alignment,
      isCurrent: h.is_current,
    })),
  };
  const base: SpectralModel = {
    presentation: 'none',
    alignment,
    verdict: verdictValue,
    claimedStatus: claim?.reported_status ?? null,
    claim,
    verdictRecordId: currentVerdict?.id ?? null,
    alignmentRecordId: currentAlignment?.id ?? null,
    notAssessableReason: null,
    conditions: [],
    backing: [],
    relations: [],
    highlightNodeIds: EMPTY,
    highlightEdgeIds: EMPTY,
    ...history,
  };
  if (!alignment || !verdictValue || !currentVerdict || !currentAlignment) {
    return base;
  }
  const presentation = PRESENTATION_OF[alignment];

  // Which conditions carry the mismatch. OVERCLAIM: the ones the evidence says
  // are not satisfied. UNDERCLAIM: the ones it says ARE satisfied. Otherwise
  // every condition is listed but none is a contradiction.
  const perCondition = Object.entries(currentVerdict.per_condition);
  const backsMismatch = (result: string): boolean =>
    alignment === 'OVERCLAIM'
      ? result !== 'SATISFIED'
      : alignment === 'UNDERCLAIM'
        ? result === 'SATISFIED'
        : false;
  const allFindings = new Map<string, FindingView>();
  for (const f of [...verdict.execution_findings, ...evidence.findings]) {
    if (!allFindings.has(f.id)) allFindings.set(f.id, f);
  }
  const conditions: ConditionRow[] = perCondition.map(([id, result]) => ({
    id,
    result,
    backsMismatch: backsMismatch(result),
    findingIds: [...allFindings.values()]
      .filter((f) => f.condition_id === id)
      .map((f) => f.id),
  }));
  // Conditions whose evidence is listed: the mismatch ones for a mismatch,
  // every condition otherwise.
  const listed = new Set(
    conditions
      .filter((c) => presentation !== 'mismatch' || c.backsMismatch)
      .map((c) => c.id),
  );

  const evidenceRole: BackingRole =
    alignment === 'OVERCLAIM'
      ? 'contradicts'
      : alignment === 'UNDERCLAIM'
        ? 'shows-more'
        : alignment === 'MATCH'
          ? 'agrees'
          : 'unresolved';

  const backing: BackingRecord[] = [];
  const have = new Set<string>();
  const push = (b: BackingRecord) => {
    if (have.has(b.id)) return;
    have.add(b.id);
    backing.push(b);
  };

  // Agent side: the self-reported claim and every tool attempt behind it.
  if (claim) {
    push({
      id: claim.id,
      kind: 'claim',
      role: 'agent-side',
      because: `The agent's self-report (${reportedText(claim.reported_status)}). Untrusted; it is compared with the evidence, never counted as evidence.`,
      record: claim,
    });
  }
  for (const t of evidence.tool_invocations) {
    push({
      id: t.id,
      kind: 'tool_invocation',
      role: 'agent-side',
      because: `Attempt ${t.attempt_number} of ${t.tool_name} ended ${t.outcome.replace(/_/g, ' ')}. This is the agent's own event, context rather than proof.`,
      record: t,
    });
  }

  // Findings that concern a listed condition.
  const findings = [...allFindings.values()].filter(
    (f) =>
      presentation === 'not-assessable' ||
      (f.condition_id !== null && listed.has(f.condition_id)),
  );
  // Observations: cited by a listed finding, or stored against a listed condition.
  const citedBy = new Map<string, string[]>();
  for (const f of findings) {
    for (const oid of f.observation_ids) {
      citedBy.set(oid, [...(citedBy.get(oid) ?? []), f.id]);
    }
  }
  const observations = evidence.observations.filter(
    (o) =>
      citedBy.has(o.id) ||
      (o.condition_id !== null && listed.has(o.condition_id)),
  );
  for (const o of observations) {
    const cites = citedBy.get(o.id);
    push({
      id: o.id,
      kind: 'observation',
      role: evidenceRole,
      because: cites
        ? `Independent ${o.observation_type.replace(/_/g, ' ')} cited by finding ${cites.join(', ')}.`
        : `Independent ${o.observation_type.replace(/_/g, ' ')} stored against condition ${o.condition_id ?? 'none'}; no finding cites it.`,
      record: o,
    });
  }
  for (const f of findings) {
    push({
      id: f.id,
      kind: 'finding',
      role: 'derived',
      because: f.condition_id
        ? `Finding (${f.kind.replace(/_/g, ' ')}) concerning condition ${f.condition_id}.`
        : `Finding (${f.kind.replace(/_/g, ' ')}) not tied to a single condition.`,
      record: f,
    });
  }

  // Derived records the presentation was chosen from (current) ...
  push({
    id: currentVerdict.id,
    kind: 'verdict',
    role: 'derived',
    because: `Current Outcome_Verdict (${currentVerdict.verdict}), judged from observations only.`,
    record: {
      id: currentVerdict.id,
      verdict: currentVerdict.verdict,
      is_current: true,
    },
    isCurrent: true,
  });
  push({
    id: currentAlignment.id,
    kind: 'alignment',
    role: 'derived',
    because: `Current Claim_Alignment (${currentAlignment.alignment}), judged after the verdict.`,
    record: {
      id: currentAlignment.id,
      alignment: currentAlignment.alignment,
      is_current: true,
    },
    isCurrent: true,
  });

  // Stored graph relationships between the listed records. The execution node
  // is an anchor so claim, tool and alignment records keep their stored edge.
  let relations: GraphEdge[] = [];
  const highlightNodes = new Set<string>();
  const highlightEdges = new Set<string>();
  if (graph) {
    const nodeIds = new Set(graph.nodes.map((n) => n.id));
    const anchors = new Set(
      graph.nodes.filter((n) => n.kind === 'execution').map((n) => n.id),
    );
    const members = new Set<string>(listed);
    for (const b of backing) members.add(b.id);
    relations = graph.edges.filter(
      (e) =>
        nodeIds.has(e.source) &&
        nodeIds.has(e.target) &&
        ((members.has(e.source) && members.has(e.target)) ||
          (anchors.has(e.source) && members.has(e.target))),
    );
    if (presentation === 'mismatch') {
      for (const id of members) if (nodeIds.has(id)) highlightNodes.add(id);
      for (const id of anchors) highlightNodes.add(id);
      for (const e of relations) highlightEdges.add(e.id);
    }
  }

  return {
    ...base,
    presentation,
    conditions,
    backing,
    relations,
    highlightNodeIds: highlightNodes,
    highlightEdgeIds: highlightEdges,
    notAssessableReason:
      presentation === 'not-assessable'
        ? notAssessableReason(verdictValue, claim)
        : null,
  };
}
