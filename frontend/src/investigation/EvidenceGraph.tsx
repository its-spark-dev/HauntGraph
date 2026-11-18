import { useMemo, type KeyboardEvent } from 'react';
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
  IdChip,
  ReactFlowNodeFrame,
  type GlyphSpec,
  type StateRef,
} from '../design';
import { EmptyNotice } from './StatusViews';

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
  independent_observation: { shape: 'circle', mark: 'crosshair' },
  derived_finding: { shape: 'triangleUp', mark: 'bang' },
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
  const kindLabel = KIND_LABEL[n.kind] ?? n.kind;
  return (
    <>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      {state ? (
        <ReactFlowNodeFrame
          state={state}
          kind={kindLabel}
          title={n.label}
          recordId={n.id}
          selected={selected}
        >
          <RoleLine node={n} spectral={spectral} />
        </ReactFlowNodeFrame>
      ) : (
        <div className="inv-node" data-selected={selected ? 'true' : 'false'}>
          <span className="inv-node__kind">{kindLabel}</span>
          <span className="inv-node__title">{n.label}</span>
          <RoleLine node={n} spectral={spectral} />
          <IdChip value={n.id} label={`${kindLabel} id`} copyable={false} />
        </div>
      )}
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </>
  );
}

const nodeTypes = { evidence: EvidenceNode };

export default function EvidenceGraph({
  graph,
  selectedId,
  onSelect,
  highlight,
}: {
  graph: GraphView;
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** Stored node/edge ids the active Spectral_View marks as backing a mismatch. */
  highlight?: {
    nodes: ReadonlySet<string>;
    edges: ReadonlySet<string>;
  };
}) {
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
        },
        ariaLabel: `${n.kind} ${n.label}`,
      };
    });
  }, [graph.nodes, selectedId, highlight]);

  const labelOf = useMemo(() => {
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    return (id: string) => {
      const n = byId.get(id);
      return n ? `${KIND_LABEL[n.kind] ?? n.kind} ${n.label}` : id;
    };
  }, [graph.nodes]);
  const edges = useMemo<Edge[]>(
    () =>
      graph.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.relation,
        animated: false,
        focusable: true,
        className: highlight?.edges.has(e.id) ? 'spx-edge-hl' : undefined,
        ariaLabel: `${labelOf(e.source)} ${e.relation} ${labelOf(e.target)} (${e.basis_detail})`,
      })),
    [graph.edges, labelOf, highlight],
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
      <div
        className="inv-graph"
        data-testid="evidence-graph"
        role="group"
        aria-label={`Evidence graph with ${graph.nodes.length} nodes and ${graph.edges.length} edges. Tab moves between nodes and edges; Enter inspects the focused node. The same content is listed as text below.`}
        onKeyDown={onKeyDown}
      >
        <ReactFlow
          id={`graph-${graph.execution_id}`}
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          colorMode="dark"
          fitView
          nodesDraggable={false}
          nodesConnectable={false}
          onNodeClick={(_, node) => onSelect(node.id)}
          proOptions={{ hideAttribution: true }}
          minZoom={0.2}
        >
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <details className="inv-details">
        <summary>
          Graph as text ({graph.nodes.length} nodes, {graph.edges.length}{' '}
          edges). Every edge is a stored reference.
        </summary>
        <p className="inv-subhead">Nodes</p>
        <ul className="inv-list" aria-label="Graph nodes">
          {graph.nodes.map((n) => (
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
          {graph.edges.map((e) => (
            <li key={e.id}>
              {labelOf(e.source)} <strong>{e.relation}</strong>{' '}
              {labelOf(e.target)} (<span>{e.basis_detail}</span>)
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
