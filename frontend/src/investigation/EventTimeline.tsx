import type { ReactNode } from 'react';
import type { EventsView, TimelineEvent } from '../api/types';
import {
  asAlignment,
  asClassification,
  asToolOutcome,
  asVerdict,
} from '../api/guards';
import {
  GlyphSvg,
  TimelineRow,
  type GlyphSpec,
  type StateRef,
} from '../design';
import { EmptyNotice } from './StatusViews';
import { KIND_TRUST_TEXT, TIME_BASIS_TEXT } from './evidenceIndex';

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

const FLAG_GLYPH: Record<string, GlyphSpec> = {
  late: { shape: 'triangleUp', mark: 'clock', dashed: true },
  untrusted: { shape: 'diamond', mark: 'question', dashed: true },
  superseded: { shape: 'square', mark: 'minus', dashed: true },
  historical: { shape: 'circle', mark: 'undo', dashed: true },
};

/**
 * One flag as text next to a glyph. Meaning is in the words and the glyph
 * shape; colour is never the only carrier. A flagged event is never moved:
 * it stays where the server put it.
 */
function Flag({ kind, children }: { kind: string; children: ReactNode }) {
  return (
    <span className="hg-timeline__flag" data-flag={kind}>
      <GlyphSvg spec={FLAG_GLYPH[kind]} size={14} decorative />
      <span>{children}</span>
    </span>
  );
}

function eventFlags(e: TimelineEvent): ReactNode[] {
  const out: ReactNode[] = [];
  if (e.flags.late_capture)
    out.push(
      <Flag key="late" kind="late">
        Late capture: after the observation window closed
      </Flag>,
    );
  if (e.flags.untrusted_timestamp)
    out.push(
      <Flag key="untrusted" kind="untrusted">
        Untrusted timestamp: shown at its stored time, not corrected
      </Flag>,
    );
  if (e.flags.superseded)
    out.push(
      <Flag key="superseded" kind="superseded">
        Superseded: kept as evidence, no longer active
      </Flag>,
    );
  if (e.is_current === false)
    out.push(
      <Flag key="historical" kind="historical">
        Historical: replaced by a later current record
      </Flag>,
    );
  return out;
}

/**
 * The stored-event timeline, in the order the server returned it (logical
 * time, ties broken by record id ULID). The client never re-sorts: a late or
 * untrusted event is flagged in place, not moved.
 */
export function EventTimeline({
  events,
  selectedId,
  onSelect,
  label = 'Evidence timeline',
}: {
  events: EventsView;
  selectedId: string | null;
  onSelect: (id: string) => void;
  label?: string;
}) {
  if (events.events.length === 0) {
    return (
      <div data-testid="timeline-empty">
        <EmptyNotice>
          {events.as_of
            ? `No events were recorded at or before ingestion_seq ${events.as_of.seq}.`
            : 'No events were recorded.'}
        </EmptyNotice>
      </div>
    );
  }
  return (
    <>
      <p className="inv-meta">
        In the server&apos;s order: logical time ascending, ties broken by
        record id (ULID). Wall-clock time is not used. Captured facts are placed
        by capture_ts; derived records are placed by the time they were
        evaluated or recorded and say so.
      </p>
      <ol className="hg-timeline" data-testid="timeline" aria-label={label}>
        {events.events.map((e) => {
          const flags = eventFlags(e);
          const basis = TIME_BASIS_TEXT[e.time_basis];
          const cls = asClassification(
            typeof e.data.classification === 'string'
              ? e.data.classification
              : null,
          );
          return (
            <TimelineRow
              key={`${e.kind}-${e.record_id}`}
              timestamp={e.logical_time}
              timeLabel={basis.short}
              recordId={e.record_id}
              marker={markerOf(e)}
              classification={cls ?? undefined}
              selected={e.record_id === selectedId}
              onSelect={() => onSelect(e.record_id)}
              detail={
                <>
                  <span>{e.evidence_role.replace(/_/g, ' ')}</span>
                  <span>
                    {e.ingestion_seq === null
                      ? 'no ingestion_seq (derived or structural record)'
                      : `ingestion_seq ${e.ingestion_seq}`}
                  </span>
                  <span className="hg-sr-only">
                    {`${KIND_TRUST_TEXT[e.kind]} ${basis.long}`}
                  </span>
                  {flags}
                </>
              }
            >
              <strong>{e.kind.replace(/_/g, ' ')}</strong>: {e.label}
            </TimelineRow>
          );
        })}
      </ol>
    </>
  );
}
