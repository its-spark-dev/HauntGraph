import type { EvidenceClassification } from '../../domain/types';
import { StateBadge } from './StateBadge';

export interface EvidenceClassTagProps {
  classification: EvidenceClassification;
  className?: string;
}

/**
 * Evidence_Classification tag. Place it adjacent to every displayed evidence
 * item (R7.9). Hypothesis and Unknown use a dashed glyph: never rendered as a
 * Recorded_Fact.
 */
export function EvidenceClassTag({
  classification,
  className,
}: EvidenceClassTagProps) {
  return (
    <StateBadge
      state={{ domain: 'classification', value: classification }}
      size="sm"
      className={className}
    />
  );
}
