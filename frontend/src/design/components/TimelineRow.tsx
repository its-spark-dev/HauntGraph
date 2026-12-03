import { useId, type ReactNode } from 'react';
import type { EvidenceClassification } from '../../domain/types';
import { effectClass } from '../metaphors';
import type { StateRef } from '../states';
import { effectFor, stateColorStyle } from '../stateStyle';
import { EvidenceClassTag } from './EvidenceClassTag';
import { IdChip } from './IdChip';
import { StateBadge } from './StateBadge';

export interface TimelineRowProps {
  /** Capture_Timestamp string exactly as stored; shown in monospace. */
  timestamp: string;
  /** What happened. */
  children: ReactNode;
  /** Stable id of the backing record. */
  recordId?: string;
  /** State marker (tool outcome, observation type/status, ...). */
  marker?: StateRef;
  classification?: EvidenceClassification;
  /**
   * Which stored time field `timestamp` comes from, in words (for example
   * "captured" or "evaluated (derived)"). Shown before the timestamp so a
   * derived record is never read as a captured fact.
   */
  timeLabel?: string;
  /** Extra line under the row: flags, sequence numbers. Text, never colour alone. */
  detail?: ReactNode;
  /**
   * Leave the timestamp and its basis out of the row line (the caller then
   * shows them in `detail`). Default false: the row shows them.
   */
  hideTimestamp?: boolean;
  selected?: boolean;
  /** Stored event kind (claim, observation, verdict, ...); styling hook only. */
  kind?: string;
  /** When set, the row body becomes a button (keyboard operable). */
  onSelect?: () => void;
}

/**
 * One row of the evidence timeline. Render
 * inside `<ol className="hg-timeline">` already sorted by capture_ts
 * ascending (tie-break: id). This primitive does no sorting or fetching.
 * The themed marker (seance pulse, flicker, fade) is bound to `marker`.
 */
export function TimelineRow({
  timestamp,
  children,
  recordId,
  marker,
  classification,
  timeLabel,
  detail,
  hideTimestamp = false,
  selected = false,
  kind,
  onSelect,
}: TimelineRowProps) {
  const detailId = useId();
  const body = (
    <>
      {hideTimestamp ? null : (
        <>
          {timeLabel ? (
            <span className="hg-timeline__basis">{timeLabel}</span>
          ) : null}
          {Number.isNaN(Date.parse(timestamp)) ? (
            <span className="hg-timeline__ts">{timestamp}</span>
          ) : (
            <time className="hg-timeline__ts" dateTime={timestamp}>
              {timestamp}
            </time>
          )}
        </>
      )}
      {marker ? <StateBadge state={marker} size="sm" /> : null}
      <span className="hg-timeline__what">{children}</span>
    </>
  );
  return (
    <li
      className={`hg-timeline__row ${marker ? effectClass(effectFor(marker)) : ''}`}
      data-selected={selected ? 'true' : 'false'}
      data-kind={kind}
      data-record-id={recordId}
      aria-current={selected ? 'true' : undefined}
      style={marker ? stateColorStyle(marker) : undefined}
    >
      {onSelect ? (
        <button
          type="button"
          className="hg-timeline__main hg-timeline__main--button"
          aria-pressed={selected}
          aria-describedby={detail ? detailId : undefined}
          onClick={onSelect}
        >
          {body}
        </button>
      ) : (
        <div className="hg-timeline__main">{body}</div>
      )}
      <span className="hg-timeline__meta">
        {classification ? (
          <EvidenceClassTag classification={classification} />
        ) : null}
        {recordId ? <IdChip value={recordId} label="Record id" /> : null}
      </span>
      {detail ? (
        <div className="hg-timeline__detail" id={detailId}>
          {detail}
        </div>
      ) : null}
    </li>
  );
}
