import { useState } from 'react';
import { truncateId } from '../ids';

export interface IdChipProps {
  /** Full stable id (type-prefixed ULID, content hash, SHA...). */
  value: string;
  /** What the id identifies, e.g. "Execution id". Used in accessible names. */
  label?: string;
  /** Max visible characters before middle truncation. */
  maxLength?: number;
  /** Show the copy button. Default true. */
  copyable?: boolean;
  className?: string;
}

/**
 * Monospace chip for stable identifiers. The visible text may be truncated,
 * but the FULL value is always exposed to assistive tech (visually hidden
 * text), as the `title`, and to the clipboard.
 */
export function IdChip({
  value,
  label = 'Identifier',
  maxLength = 16,
  copyable = true,
  className,
}: IdChipProps) {
  const [copied, setCopied] = useState(false);
  const visible = truncateId(value, maxLength);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <span
      className={`hg-idchip${className ? ` ${className}` : ''}`}
      data-truncated={visible !== value ? 'true' : 'false'}
    >
      <code className="hg-idchip__value" title={value}>
        <span aria-hidden="true">{visible}</span>
        <span className="hg-sr-only">{`${label}: ${value}`}</span>
      </code>
      {copyable ? (
        <button
          type="button"
          className="hg-idchip__copy"
          aria-label={`Copy ${label} ${value}`}
          onClick={copy}
        >
          <svg
            viewBox="0 0 24 24"
            width="14"
            height="14"
            aria-hidden="true"
            focusable="false"
          >
            <path d="M8 8h11v13H8zM5 16V3h11" />
          </svg>
        </button>
      ) : null}
      <span className="hg-sr-only" role="status" aria-live="polite">
        {copied ? 'Copied to clipboard' : ''}
      </span>
    </span>
  );
}
