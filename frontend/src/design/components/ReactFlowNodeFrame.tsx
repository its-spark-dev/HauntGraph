import type { HTMLAttributes, ReactNode } from 'react';
import { effectClass } from '../metaphors';
import { presentationOf, type StateRef } from '../states';
import { effectFor, intensityFor, stateColorStyle } from '../stateStyle';
import { GlyphSvg } from './StateGlyph';
import { IdChip } from './IdChip';

export interface ReactFlowNodeFrameProps extends Omit<
  HTMLAttributes<HTMLDivElement>,
  'title'
> {
  /** The verification state this node is bound to. */
  state: StateRef;
  /** Node kind text, e.g. "Observation" (from the stored record type). */
  kind: string;
  /** Short node title. */
  title: ReactNode;
  /** Stable id of the backing stored record. */
  recordId?: string;
  /** Selected nodes get a thick, non-colour outline. */
  selected?: boolean;
  children?: ReactNode;
}

/**
 * INTEGRATION POINT (Task 16.3): presentational frame for a React Flow custom
 * node. It holds no graph logic.
 *
 * Usage inside a custom node component:
 *
 *   <ReactFlowNodeFrame state={...} kind="Observation" title=... recordId=...>
 *     <Handle type="target" position={Position.Left} />
 *     ...body...
 *     <Handle type="source" position={Position.Right} />
 *   </ReactFlowNodeFrame>
 *
 * React Flow owns focus/keyboard selection (`nodesFocusable`); this frame
 * only renders state: glyph + label + themed effect (see `metaphors.ts`).
 * CSS hooks: `.hg-node`, `[data-domain]`, `[data-state]`, `[data-selected]`.
 */
export function ReactFlowNodeFrame({
  state,
  kind,
  title,
  recordId,
  selected = false,
  children,
  className,
  ...rest
}: ReactFlowNodeFrameProps) {
  const p = presentationOf(state);
  return (
    <div
      {...rest}
      className={`hg-node ${effectClass(effectFor(state))}${className ? ` ${className}` : ''}`}
      data-domain={state.domain}
      data-state={state.value}
      data-intensity={intensityFor(state)}
      data-selected={selected ? 'true' : 'false'}
      style={{ ...stateColorStyle(state), ...rest.style }}
    >
      <div className="hg-node__header">
        <GlyphSvg spec={p.glyph} decorative size={18} />
        <span className="hg-node__kind">{kind}</span>
        <span className="hg-node__state">{p.label}</span>
      </div>
      <div className="hg-node__title">{title}</div>
      {children ? <div className="hg-node__body">{children}</div> : null}
      {recordId ? (
        <IdChip value={recordId} label={`${kind} id`} copyable={false} />
      ) : null}
    </div>
  );
}
