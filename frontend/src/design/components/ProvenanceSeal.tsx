import type { ProvenanceTrust } from '../states';
import { StateBadge } from './StateBadge';

export interface ProvenanceSealProps {
  trust: ProvenanceTrust;
  /** Optional extra context, e.g. "git" or a short reason. Shown as text. */
  detail?: string;
  className?: string;
}

/**
 * Solid seal (verified) or cracked, dashed seal (unverified). The label text
 * and the intact/cracked glyph carry the meaning; colour only reinforces it.
 * Map server fix evidence with `trustFromFixEvidence`.
 */
export function ProvenanceSeal({
  trust,
  detail,
  className,
}: ProvenanceSealProps) {
  return (
    <span className={`hg-seal${className ? ` ${className}` : ''}`}>
      <StateBadge state={{ domain: 'provenance', value: trust }} size="lg" />
      {detail ? <span className="hg-seal__detail">{detail}</span> : null}
    </span>
  );
}
