import { domainLabel, presentationOf, type StateRef } from '../states';
import { effectFor, intensityFor, stateColorStyle } from '../stateStyle';
import { effectClass } from '../metaphors';
import { StateGlyph } from './StateGlyph';

export interface StateBadgeProps {
  state: StateRef;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

/**
 * Shared badge: glyph + visible text label + themed effect. The accessible
 * name is "<Vocabulary>: <Label>" (for example "Verdict: Violation"); the
 * visible label is always rendered, so removing the theme loses nothing.
 */
export function StateBadge({ state, size = 'md', className }: StateBadgeProps) {
  const p = presentationOf(state);
  const effect = effectFor(state);
  const classes = [
    'hg-badge',
    `hg-badge--${size}`,
    effectClass(effect),
    state.domain === 'verdict' ? 'hg-fx-haunt' : '',
    className ?? '',
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <span
      className={classes}
      role="img"
      aria-label={`${domainLabel[state.domain]}: ${p.label}`}
      title={p.description}
      data-domain={state.domain}
      data-state={state.value}
      data-intensity={intensityFor(state)}
      style={stateColorStyle(state)}
    >
      <StateGlyph state={state} decorative size={size === 'lg' ? 26 : 18} />
      <span className="hg-badge__label">{p.label}</span>
    </span>
  );
}
