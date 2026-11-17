import type { ReactNode } from 'react';
import { describeError } from '../api/describeError';

export function LoadingNotice({ what }: { what: string }) {
  return (
    <p className="inv-status" role="status" aria-live="polite">
      <span className="inv-status__mark" aria-hidden="true">
        …
      </span>
      Loading {what}
    </p>
  );
}

export function EmptyNotice({ children }: { children: ReactNode }) {
  return (
    <p className="inv-status inv-status--empty" role="status">
      <span className="inv-status__mark" aria-hidden="true">
        ∅
      </span>
      {children}
    </p>
  );
}

export function ErrorNotice({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const d = describeError(error);
  return (
    <div
      className="inv-error"
      role="alert"
      data-kind={d.kind}
      data-testid="error-notice"
    >
      <p className="inv-error__title">
        <span aria-hidden="true">⚠ </span>
        {d.title}
      </p>
      <p>{d.detail}</p>
      {onRetry && d.retryable ? (
        <button type="button" className="inv-button" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}
