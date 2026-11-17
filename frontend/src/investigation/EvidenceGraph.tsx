import { useMemo } from 'react';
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
import type { GraphEvidenceRole, GraphNode, GraphView } from '../api/types';
import { ReactFlowNodeFrame, type StateRef } from '../design';
import { KIND_LABEL, type InspectableKind } from './evidenceIndex';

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

const COL_WIDTH = 270;
const ROW_HEIGHT = 130;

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

interface EvidenceNodeData extends Record<string, unknown> {
  graphNode: GraphNode;
  selected: boolean;
}

function EvidenceNode({ data }: NodeProps<Node<EvidenceNodeData>>) {
  const { graphNode: n, selected } = data;
  const state = stateOf(n);
  const kindLabel = KIND_LABEL[n.kind as InspectableKind] ?? n.kind;
  const historical = n.is_current === false;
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
          <span className="inv-node__role">{ROLE_LABEL[n.evidence_role]}</span>
          {historical ? ' · historical' : null}
        </ReactFlowNodeFrame>
      ) : (
        <div className="inv-node" data-selected={selected ? 'true' : 'false'}>
          <span className="inv-node__kind">{kindLabel}</span>
          <span className="inv-node__title">{n.label}</span>
          <span className="inv-node__role">{ROLE_LABEL[n.evidence_role]}</span>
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
}: {
  graph: GraphView;
  selectedId: string | null;
  onSelect: (id: string) => void;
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
        data: { graphNode: n, selected: n.id === selectedId },
        draggable: false,
        connectable: false,
        ariaLabel: `${n.kind} ${n.label}`,
      };
    });
  }, [graph.nodes, selectedId]);

  const edges = useMemo<Edge[]>(
    () =>
      graph.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.relation.replace(/_/g, ' '),
        animated: false,
        focusable: true,
        ariaLabel: `${e.relation} (${e.basis_detail})`,
      })),
    [graph.edges],
  );

  if (graph.nodes.length === 0) {
    return <p className="inv-status">The graph has no nodes.</p>;
  }

  return (
    <div>
      <div
        className="inv-graph"
        data-testid="evidence-graph"
        role="group"
        aria-label={`Evidence graph with ${graph.nodes.length} nodes and ${graph.edges.length} edges`}
      >
        <ReactFlow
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
          Relationships as text ({graph.edges.length}). Every edge is a stored
          reference.
        </summary>
        <ul className="inv-list">
          {graph.edges.map((e) => (
            <li key={e.id}>
              <code>{e.source.slice(-6)}</code> {e.relation.replace(/_/g, ' ')}{' '}
              <code>{e.target.slice(-6)}</code> (<span>{e.basis_detail}</span>)
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
