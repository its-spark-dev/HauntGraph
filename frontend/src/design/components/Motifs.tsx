/**
 * Inline SVG motifs of the haunted forensic observatory. They aid
 * comprehension (a lens reveals, a chain links evidence, a seal certifies) and
 * are decorative by default: `aria-hidden`, no focus. Pass `label` only where
 * the motif is the sole carrier of a meaning (none currently are).
 * Colour comes from `currentColor`; no remote assets.
 */
import type { ReactNode } from 'react';

export interface MotifProps {
  size?: number;
  /** Makes the motif a labelled image instead of decoration. */
  label?: string;
  className?: string;
}

function Svg({
  size = 20,
  label,
  className,
  children,
}: MotifProps & { children: ReactNode }) {
  const a11y = label
    ? { role: 'img' as const, 'aria-label': label }
    : { 'aria-hidden': true as const };
  return (
    <svg
      className={`hg-motif${className ? ` ${className}` : ''}`}
      viewBox="0 0 24 24"
      width={size}
      height={size}
      focusable="false"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      {...a11y}
    >
      {children}
    </svg>
  );
}

/** Brand mark: an observation ring crossed by a trace that breaks (a ghost). */
export function SpectralTrace(p: MotifProps) {
  return (
    <Svg {...p}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M2.5 13.5h4l2-4.5 3 8 2.5-6 1.5 2.5h6" />
      <path d="M17.5 5.2l1.2-1.2" strokeDasharray="1 2.6" />
    </Svg>
  );
}

/** A ghost outline: what an agent reports, present but unverified. */
export function GhostOutline(p: MotifProps) {
  return (
    <Svg {...p}>
      <path
        d="M5.5 20.5V10a6.5 6.5 0 0 1 13 0v10.5l-2.2-1.8-2.1 1.8-2.2-1.8-2.2 1.8-2.1-1.8z"
        strokeDasharray="3 2.4"
      />
      <path d="M9.5 10.5h.01M14.5 10.5h.01" strokeWidth={2.4} />
    </Svg>
  );
}

/** A forensic lens: the Spectral_View reveal. */
export function ForensicLens(p: MotifProps) {
  return (
    <Svg {...p}>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="M15.4 15.4L21 21" strokeWidth={2.2} />
      <path d="M7.5 10.5h6M10.5 7.5v6" strokeDasharray="1 2" />
    </Svg>
  );
}

/** Linked records: the evidence trail. */
export function EvidenceChain(p: MotifProps) {
  return (
    <Svg {...p}>
      <rect x="2.5" y="8.5" width="8" height="7" rx="3.5" />
      <rect x="13.5" y="8.5" width="8" height="7" rx="3.5" />
      <path d="M9 12h6" />
    </Svg>
  );
}

/** An intact seal: the independent witness stands behind this outcome. */
export function VerifiedSeal(p: MotifProps) {
  return (
    <Svg {...p}>
      <path d="M12 2.5l8 3v6.2c0 4.6-3.2 8.2-8 9.8-4.8-1.6-8-5.2-8-9.8V5.5z" />
      <path d="M8.5 12l2.5 2.5L15.8 9.5" />
    </Svg>
  );
}
