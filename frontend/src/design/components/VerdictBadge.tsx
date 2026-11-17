import type { Verdict } from '../../domain/types';
import { StateBadge } from './StateBadge';

export interface VerdictBadgeProps {
  verdict: Verdict;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

/** Outcome_Verdict badge (severity palette: teal / red / amber / slate). */
export function VerdictBadge({ verdict, size, className }: VerdictBadgeProps) {
  return (
    <StateBadge
      state={{ domain: 'verdict', value: verdict }}
      size={size}
      className={className}
    />
  );
}
