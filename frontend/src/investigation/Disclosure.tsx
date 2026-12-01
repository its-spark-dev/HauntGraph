import type { ReactNode } from 'react';

/**
 * A collapsible detail section built on native `<details>/<summary>`, so it
 * is keyboard operable (Tab to the summary, Enter or Space toggles) and
 * exposes its expanded state to assistive technology without extra ARIA.
 * Collapsing only hides content: every record inside stays in the DOM and
 * keeps its ids and Inspect buttons once opened.
 */
export function Disclosure({
  summary,
  children,
  testId,
  defaultOpen = false,
  className,
}: {
  summary: ReactNode;
  children: ReactNode;
  testId?: string;
  defaultOpen?: boolean;
  className?: string;
}) {
  return (
    <details
      className={`inv-disclosure${className ? ` ${className}` : ''}`}
      data-testid={testId}
      open={defaultOpen || undefined}
    >
      <summary>{summary}</summary>
      <div className="inv-disclosure__body">{children}</div>
    </details>
  );
}
