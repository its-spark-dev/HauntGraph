import type { EventsView, TimelineEvent } from '../api/types';
import { asAlignment, asToolOutcome, asVerdict } from '../api/guards';
import { TimelineRow, type StateRef } from '../design';
import { EmptyNotice } from './StatusViews';

function markerOf(e: TimelineEvent): StateRef | undefined {
  const s = (k: string) => (typeof e.data[k] === 'string' ? e.data[k] : '');
  if (e.kind === 'verdict') {
    const v = asVerdict(s('verdict') as string);
    return v ? { domain: 'verdict', value: v } : undefined;
  }
  if (e.kind === 'alignment') {
    const v = asAlignment(s('alignment') as string);
    return v ? { domain: 'alignment', value: v } : undefined;
  }
  if (e.kind === 'tool_invocation') {
    const v = asToolOutcome(s('outcome') as string);
    return v ? { domain: 'toolOutcome', value: v } : undefined;
  }
  return undefined;
}

export function EventTimeline({
  events,
  selectedId,
  onSelect,
}: {
  events: EventsView;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (events.events.length === 0) {
    return <EmptyNotice>No events were recorded.</EmptyNotice>;
  }
  return (
    <>
      <p className="inv-meta">
        Ordered by logical time, ties broken by record id. Wall-clock time is
        not used.
      </p>
      <ol className="hg-timeline" data-testid="timeline">
        {events.events.map((e) => {
          const notes = [
            e.is_current === false ? 'historical' : null,
            e.flags.superseded ? 'superseded' : null,
            e.flags.late_capture ? 'late capture' : null,
            e.flags.untrusted_timestamp ? 'untrusted timestamp' : null,
          ].filter(Boolean);
          return (
            <TimelineRow
              key={`${e.kind}-${e.record_id}`}
              timestamp={e.logical_time}
              recordId={e.record_id}
              marker={markerOf(e)}
              selected={e.record_id === selectedId}
              onSelect={() => onSelect(e.record_id)}
            >
              <strong>{e.kind.replace(/_/g, ' ')}</strong>: {e.label}
              {notes.length > 0 ? ` (${notes.join(', ')})` : ''}
            </TimelineRow>
          );
        })}
      </ol>
    </>
  );
}
