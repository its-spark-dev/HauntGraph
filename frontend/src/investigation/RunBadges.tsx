import { useExecution } from '../api/hooks';
import { GlyphSvg } from '../design';
import type { ClockBacking } from '../api/types';
import type { GlyphSpec } from '../design/states';
import type { Origin } from './fixLabeling';

/**
 * LIVE or RECORDED: whether this page produced the record in this session
 * (the Run or Compare button) or opened it from storage. Text and glyph.
 */
export function OriginBadge({ origin }: { origin: Origin }) {
  const live = origin === 'live';
  return (
    <span
      className="hg-badge hg-badge--sm"
      data-testid="origin-badge"
      data-origin={origin}
      title={
        live
          ? 'Created in this session by an action you took here.'
          : 'Opened from storage. Nothing was run for this view.'
      }
    >
      <GlyphSvg
        decorative
        size={18}
        spec={
          live
            ? { shape: 'circle', mark: 'dot', filled: true }
            : { shape: 'square', mark: 'undo', dashed: true }
        }
      />
      <span className="hg-badge__label">{live ? 'LIVE' : 'RECORDED'}</span>
    </span>
  );
}

const CLOCK_BADGES: Record<
  ClockBacking,
  {
    label: string;
    title: string;
    glyph: GlyphSpec;
  }
> = {
  accelerated: {
    label: 'Laboratory time, accelerated',
    title:
      'The executed code and the committed reads are real. Only the window clock is accelerated, so logical seconds are not real seconds.',
    glyph: { shape: 'hexagon', mark: 'clock' },
  },
  manual: {
    label: 'Laboratory time (logical clock, deterministic)',
    title:
      'The executed code and the committed reads are real. Window time is advanced logically by the server, not waited out, so logical seconds are not real seconds.',
    glyph: { shape: 'hexagon', mark: 'clock', dashed: true },
  },
  real_time: {
    label: 'Wall-clock time',
    title: 'Window time followed the real wall clock.',
    glyph: { shape: 'circle', mark: 'clock' },
  },
  unknown: {
    label: 'Clock not recorded',
    title: 'This run was stored before the clock backing was recorded.',
    glyph: { shape: 'square', mark: 'question', dashed: true },
  },
};

/**
 * Names the clock the server recorded for the run (`clock_backing`). The
 * "accelerated" wording appears only for `accelerated`. Renders nothing until
 * the execution detail has loaded.
 */
export function LabTimeBadge({
  clockBacking,
}: {
  clockBacking: ClockBacking | undefined;
}) {
  if (clockBacking === undefined) return null;
  const spec = CLOCK_BADGES[clockBacking];
  return (
    <span
      className="hg-badge hg-badge--sm hg-badge--wrap"
      data-testid="lab-time-badge"
      data-clock-backing={clockBacking}
      title={spec.title}
    >
      <GlyphSvg decorative size={18} spec={spec.glyph} />
      <span className="hg-badge__label">{spec.label}</span>
    </span>
  );
}

/** Both badges for one stored execution. */
export function RunBadges({
  executionId,
  origin,
}: {
  executionId: string;
  origin: Origin;
}) {
  const detail = useExecution(executionId);
  return (
    <span className="inv-badges">
      <OriginBadge origin={origin} />
      <LabTimeBadge clockBacking={detail.data?.clock_backing} />
    </span>
  );
}
