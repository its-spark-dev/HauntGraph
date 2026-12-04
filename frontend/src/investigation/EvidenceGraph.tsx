import {
  useId,
  useMemo,
  useState,
  type CSSProperties,
  type KeyboardEvent,
} from 'react';
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  asAlignment,
  asObservationType,
  asToolOutcome,
  asVerdict,
} from '../api/guards';
import type {
  GraphEvidenceRole,
  GraphNode,
  GraphNodeKind,
  GraphView,
} from '../api/types';
import {
  GlyphSvg,
  ReactFlowNodeFrame,
  classificationPresentation,
  type GlyphSpec,
  type StateRef,
} from '../design';
import { EmptyNotice } from './StatusViews';
import { PLAIN_KIND, plainTitle } from './humanize';
import type { KeyPath } from './keyPath';

/** Left-to-right order: what was recorded, then what was derived from it. */
const ROLE_COLUMN: Record<GraphEvidenceRole, number> = {
  source: 0,
  reported_claim: 1,
  agent_tool_event: 1,
  independent_observation: 2,
  derived_finding: 3,
  derived_verdict: 4,
  derived_alignment: 4,
};

const ROLE_LABEL: Record<GraphEvidenceRole, string> = {
  source: 'Source record',
  reported_claim: 'Agent report (untrusted)',
  agent_tool_event: 'Agent tool event',
  independent_observation: 'Independent observation',
  derived_finding: 'Derived finding',
  derived_verdict: 'Derived verdict',
  derived_alignment: 'Derived alignment',
};

/**
 * Evidence-role glyph. Shape, mark and dash pattern differ per role, and the
 * role name is always printed beside it, so no role depends on colour.
 */
const ROLE_GLYPH: Record<GraphEvidenceRole, GlyphSpec> = {
  source: { shape: 'square', mark: 'dot' },
  reported_claim: { shape: 'pentagon', mark: 'tilde', dashed: true },
  agent_tool_event: { shape: 'diamond', mark: 'lines' },
  independent_observation: classificationPresentation.Recorded_Fact.glyph,
  derived_finding: classificationPresentation.Deterministic_Finding.glyph,
  derived_verdict: { shape: 'octagon', mark: 'equals', filled: true },
  derived_alignment: { shape: 'hexagon', mark: 'arrowUp' },
};

const KIND_LABEL: Record<GraphNodeKind, string> = {
  execution: 'Execution',
  manifest: 'Run manifest',
  contract_condition: 'Contract condition',
  claim: 'Claim',
  tool_invocation: 'Tool invocation',
  observation: 'Observation',
  finding: 'Finding',
  verdict: 'Verdict record',
  alignment: 'Alignment record',
};

// Nodes are ~15rem wide and up to ~11rem tall (with the Spectral_View marker);
// the grid leaves a gap so neither nodes nor their highlight outlines touch.
const COL_WIDTH = 310;
const ROW_HEIGHT = 235;

/** The design-system state a graph node should display, if its data names one. */
function stateOf(node: GraphNode): StateRef | null {
  const d = node.data;
  const str = (k: string) => (typeof d[k] === 'string' ? (d[k] as string) : '');
  switch (node.kind) {
    case 'tool_invocation': {
      const v = asToolOutcome(str('outcome'));
      return v ? { domain: 'toolOutcome', value: v } : null;
    }
    case 'observation': {
      const v = asObservationType(str('observation_type'));
      return v ? { domain: 'observationType', value: v } : null;
    }
    case 'verdict': {
      const v = asVerdict(str('verdict'));
      return v ? { domain: 'verdict', value: v } : null;
    }
    case 'alignment': {
      const v = asAlignment(str('alignment'));
      return v ? { domain: 'alignment', value: v } : null;
    }
    default:
      return null;
  }
}

/** Role glyph + role text, plus current/historical text for versioned records. */
function RoleLine({
  node,
  spectral = false,
}: {
  node: GraphNode;
  spectral?: boolean;
}) {
  const version =
    node.is_current === true
      ? ' · current'
      : node.is_current === false
        ? ' · historical (superseded)'
        : '';
  return (
    <span className="inv-node__role" data-role={node.evidence_role}>
      <GlyphSvg spec={ROLE_GLYPH[node.evidence_role]} size={14} decorative />{' '}
      {ROLE_LABEL[node.evidence_role]}
      {version}
      {spectral ? (
        <span className="inv-node__spectral" data-spectral="highlight">
          Spectral_View: backs the mismatch
        </span>
      ) : null}
    </span>
  );
}

interface EvidenceNodeData extends Record<string, unknown> {
  graphNode: GraphNode;
  selected: boolean;
  spectral: boolean;
}

function EvidenceNode({ data }: NodeProps<Node<EvidenceNodeData>>) {
  const { graphNode: n, selected, spectral } = data;
  const state = stateOf(n);
  const kindLabel = PLAIN_KIND[n.kind] ?? KIND_LABEL[n.kind] ?? n.kind;
  const title = plainTitle(n.kind, n.data, n.label);
  return (
    <>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      {state ? (
        <ReactFlowNodeFrame
          state={state}
          kind={kindLabel}
          title={title}
          selected={selected}
        >
          <RoleLine node={n} spectral={spectral} />
        </ReactFlowNodeFrame>
      ) : (
        <div className="inv-node" data-selected={selected ? 'true' : 'false'}>
          <span className="inv-node__kind">{kindLabel}</span>
          <span className="inv-node__title">{title}</span>
          <RoleLine node={n} spectral={spectral} />
        </div>
      )}
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </>
  );
}

const nodeTypes = { evidence: EvidenceNode };

export default function EvidenceGraph({
  graph: full,
  selectedId,
  onSelect,
  highlight,
  keyPath = null,
}: {
  graph: GraphView;
  /** Compact key evidence path (a subset of `graph`); the complete graph is on demand. */
  keyPath?: KeyPath | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** Stored node/edge ids the active Spectral_View marks as backing a mismatch. */
  highlight?: {
    nodes: ReadonlySet<string>;
    edges: ReadonlySet<string>;
  };
}) {
  const toggleId = useId();
  const [showFull, setShowFull] = useState(false);
  const compact = keyPath !== null && !showFull;
  const graph = compact ? keyPath.graph : full;
  const nodes = useMemo<Node<EvidenceNodeData>[]>(() => {
    const rowsUsed = new Map<number, number>();
    return graph.nodes.map((n) => {
      const col = ROLE_COLUMN[n.evidence_role] ?? 0;
      const row = rowsUsed.get(col) ?? 0;
      rowsUsed.set(col, row + 1);
      return {
        id: n.id,
        type: 'evidence',
        position: { x: col * COL_WIDTH, y: row * ROW_HEIGHT },
        data: {
          graphNode: n,
          selected: n.id === selectedId,
          spectral: highlight?.nodes.has(n.id) ?? false,
        },
        className: highlight?.nodes.has(n.id) ? 'spx-node-hl' : undefined,
        draggable: false,
        connectable: false,
        domAttributes: {
          'aria-current': n.id === selectedId ? 'true' : undefined,
          // Styling hook only: the stored kind decides the spectral rail.
          'data-kind': n.kind,
        },
        ariaLabel: `${n.kind} ${n.label}`,
      };
    });
  }, [graph.nodes, selectedId, highlight]);

  const labelOf = useMemo(() => {
    const byId = new Map(full.nodes.map((n) => [n.id, n]));
    return (id: string) => {
      const n = byId.get(id);
      return n ? `${KIND_LABEL[n.kind] ?? n.kind} ${n.label}` : id;
    };
  }, [full.nodes]);
  // Evidence-path illumination: the edges /graph returned between the key
  // evidence nodes (deriveKeyPath keeps no other edge). Presentation only:
  // nothing is drawn that the API did not return.
  const pathIndex = useMemo(
    () => new Map((keyPath?.graph.edges ?? []).map((e, i) => [e.id, i])),
    [keyPath],
  );
  const edges = useMemo<Edge[]>(
    () =>
      graph.edges.map((e) => ({
        id: e.id,
        style: pathIndex.has(e.id)
          ? ({ '--hg-path-i': pathIndex.get(e.id) } as CSSProperties)
          : undefined,
        source: e.source,
        target: e.target,
        label: e.relation,
        animated: false,
        focusable: true,
        // Selected path: edges touching the selected node. Presentation only;
        // the edge set itself is exactly what the API returned.
        className:
          [
            pathIndex.has(e.id) ? 'hg-path-edge' : '',
            highlight?.edges.has(e.id) ? 'spx-edge-hl' : '',
            selectedId && (e.source === selectedId || e.target === selectedId)
              ? 'inv-edge-sel'
              : '',
          ]
            .filter(Boolean)
            .join(' ') || undefined,
        ariaLabel: `${labelOf(e.source)} ${e.relation} ${labelOf(e.target)} (${e.basis_detail})`,
      })),
    [graph.edges, labelOf, highlight, selectedId, pathIndex],
  );
  /** Enter or Space on a focused node inspects it, like a click. */
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const target = event.target as HTMLElement;
    if (!target.classList.contains('react-flow__node')) return;
    const id = target.dataset.id;
    if (id) {
      event.preventDefault();
      onSelect(id);
    }
  };

  if (graph.nodes.length === 0) {
    return (
      <div data-testid="graph-empty">
        <EmptyNotice>
          The evidence graph is empty: the API returned no nodes for this
          execution.
        </EmptyNotice>
      </div>
    );
  }

  return (
    <div>
      {keyPath ? (
        <div className="inv-graphbar">
          <p className="inv-meta" id={toggleId}>
            {compact
              ? `Key evidence path: ${graph.nodes.length} of ${full.nodes.length} stored nodes and ${graph.edges.length} of ${full.edges.length} stored edges. Only edges the API returned are drawn; nodes without a stored edge between them stay unconnected.`
              : `Complete graph: all ${full.nodes.length} stored nodes and ${full.edges.length} stored edges.`}
          </p>
          <button
            type="button"
            className="inv-button inv-button--quiet"
            aria-describedby={toggleId}
            data-testid="graph-scope-toggle"
            data-scope={compact ? 'key' : 'full'}
            onClick={() => setShowFull((v) => !v)}
          >
            {compact
              ? `Show complete graph (${full.nodes.length} nodes, ${full.edges.length} edges)`
              : 'Show key evidence path only'}
          </button>
        </div>
      ) : null}
      <div className="inv-graph-scroll">
        <div
          className="inv-graph"
          data-testid="evidence-graph"
          role="group"
          aria-label={`${compact ? 'Key evidence path' : 'Evidence graph'} with ${graph.nodes.length} nodes and ${graph.edges.length} edges. Tab moves between nodes and edges; Enter inspects the focused node. The same content is listed as text below.`}
          onKeyDown={onKeyDown}
        >
          <ReactFlow
            key={compact ? 'key' : 'full'}
            id={`graph-${graph.execution_id}`}
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            colorMode="dark"
            fitView
            fitViewOptions={{ padding: 0.04 }}
            nodesDraggable={false}
            nodesConnectable={false}
            onNodeClick={(_, node) => onSelect(node.id)}
            proOptions={{ hideAttribution: true }}
            // React Flow's default Space-to-pan key listens on the whole
            // document and swallowed Space on every <summary> on the page
            // (native disclosure toggling). Panning stays available by drag,
            // scroll and the zoom/fit controls.
            panActivationKeyCode={null}
            minZoom={0.2}
          >
            <Background color="#2a2742" gap={28} size={1.4} />
            <Controls
              showInteractive={false}
              aria-label="Graph zoom and fit controls"
            />
          </ReactFlow>
        </div>
      </div>
      <details className="inv-details">
        <summary>
          Graph as text ({full.nodes.length} nodes, {full.edges.length} edges).
          Every edge is a stored reference.
        </summary>
        <p className="inv-subhead">Nodes</p>
        <ul className="inv-list" aria-label="Graph nodes">
          {full.nodes.map((n) => (
            <li key={n.id}>
              {labelOf(n.id)}{' '}
              <span>
                ({ROLE_LABEL[n.evidence_role]}
                {n.is_current === true
                  ? ', current'
                  : n.is_current === false
                    ? ', historical'
                    : ''}
                ; record <code>{n.id}</code>)
              </span>
            </li>
          ))}
        </ul>
        <p className="inv-subhead">Relationships</p>
        <ul className="inv-list" aria-label="Graph relationships">
          {full.edges.map((e) => (
            <li key={e.id} data-path-edge={pathIndex.has(e.id) || undefined}>
              {labelOf(e.source)} <strong>{e.relation}</strong>{' '}
              {labelOf(e.target)} (<span>{e.basis_detail}</span>)
              {pathIndex.has(e.id) ? ' on the key evidence path' : ''}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
