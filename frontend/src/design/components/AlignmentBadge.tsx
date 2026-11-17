import type { ClaimAlignment } from '../../domain/types';
import { StateBadge } from './StateBadge';

export interface AlignmentBadgeProps {
  alignment: ClaimAlignment;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

/**
 * Claim_Alignment badge. Uses its OWN palette and glyph family (squares,
 * triangles, dashed circle), never the verdict colours, so alignment cannot
 * be mistaken for a verdict.
 */
export function AlignmentBadge({
  alignment,
  size,
  className,
}: AlignmentBadgeProps) {
  return (
    <StateBadge
      state={{ domain: 'alignment', value: alignment }}
      size={size}
      className={className}
    />
  );
}
