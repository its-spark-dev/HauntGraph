/**
 * The "key evidence path": a subset of the stored /graph response.
 *
 * Nodes are picked by their stored role (the claim, tool invocations, the
 * independent observations a finding cites, the finding, the current verdict
 * and alignment, and the execution they hang off). The contract condition
 * stays in the complete graph only: its edges cross the compact view.
 * Edges are ONLY the edges /graph returned between two picked nodes. Nothing
 * is created: two key nodes the API does not link are shown unconnected.
 */
import type { EvidenceView, GraphView } from '../api/types';
import type { SpectralModel } from './spectral/deriveSpectral';

export interface KeyPath {
  graph: GraphView;
  omittedNodes: number;
  omittedEdges: number;
}

export function deriveKeyPath(
  graph: GraphView,
  evidence: EvidenceView,
  spectral: SpectralModel | null,
): KeyPath | null {
  if (!spectral || spectral.presentation === 'none') return null;
  const have = new Set(graph.nodes.map((n) => n.id));
  const picked = new Set<string>();
  const add = (id: string | null | undefined) => {
    if (id && have.has(id)) picked.add(id);
  };
  for (const n of graph.nodes) if (n.kind === 'execution') picked.add(n.id);
  add(spectral.claim?.id);
  for (const t of evidence.tool_invocations) add(t.id);
  const findings = spectral.backing.filter((b) => b.kind === 'finding');
  const cited = new Set<string>();
  for (const f of findings) {
    const ids = (f.record as { observation_ids?: string[] }).observation_ids;
    for (const id of ids ?? []) cited.add(id);
    add(f.id);
  }
  const observations = spectral.backing.filter((b) => b.kind === 'observation');
  const keyObs = observations.filter((b) => cited.has(b.id));
  for (const b of keyObs.length > 0 ? keyObs : observations) add(b.id);
  add(graph.current.verdict_record_id);
  add(graph.current.alignment_record_id);
  const nodes = graph.nodes.filter((n) => picked.has(n.id));
  const edges = graph.edges.filter(
    (e) => picked.has(e.source) && picked.has(e.target),
  );
  if (nodes.length >= graph.nodes.length) return null;
  return {
    graph: { ...graph, nodes, edges },
    omittedNodes: graph.nodes.length - nodes.length,
    omittedEdges: graph.edges.length - edges.length,
  };
}
