import { ApiError, type ApiFailureKind } from './client';

export interface ErrorDescription {
  kind: ApiFailureKind;
  title: string;
  detail: string;
  /** Whether trying the same action again can help. */
  retryable: boolean;
}

/** Plain-language text for every failure the UI can show. */
export function describeError(error: unknown): ErrorDescription {
  if (!(error instanceof ApiError)) {
    return {
      kind: 'unexpected',
      title: 'Something went wrong',
      detail: 'The interface hit an unexpected error. Try again.',
      retryable: true,
    };
  }
  const wait =
    error.retryAfterSeconds !== null
      ? ` Try again in about ${Math.ceil(error.retryAfterSeconds)} second${Math.ceil(error.retryAfterSeconds) === 1 ? '' : 's'}.`
      : ' Try again shortly.';
  switch (error.kind) {
    case 'backend_unavailable':
      return {
        kind: error.kind,
        title: 'Backend unavailable',
        detail:
          'The HauntGraph API did not answer. Start it (make backend-dev) and retry. No evidence has been changed.',
        retryable: true,
      };
    case 'rate_limited':
      return {
        kind: error.kind,
        title: 'Too many requests',
        detail: `The demo server is rate limiting this client.${wait}`,
        retryable: true,
      };
    case 'at_capacity':
      return {
        kind: error.kind,
        title: 'Demo is at capacity',
        detail: `Too many scenario runs are in progress.${wait}`,
        retryable: true,
      };
    case 'request_too_large':
      return {
        kind: error.kind,
        title: 'Request too large',
        detail: 'The server rejected the request because it was too large.',
        retryable: false,
      };
    case 'storage_full':
      return {
        kind: error.kind,
        title: 'Demo storage is full',
        detail:
          'The demo evidence store has reached its limit, so new runs are refused. Stored evidence can still be read.',
        retryable: false,
      };
    case 'not_found':
      return {
        kind: error.kind,
        title: 'Not found',
        detail: error.message,
        retryable: false,
      };
    case 'validation':
      return {
        kind: error.kind,
        title: 'Request rejected',
        detail: error.message,
        retryable: false,
      };
    case 'not_equivalent':
      return {
        kind: error.kind,
        title: 'Runs are not comparable',
        detail: `${error.message}. A fix re-test needs the same task, fault configuration and seed.`,
        retryable: false,
      };
    case 'server':
      return {
        kind: error.kind,
        title: 'Server error',
        detail: `The API reported an internal error (HTTP ${error.status}).`,
        retryable: true,
      };
    default:
      return {
        kind: error.kind,
        title: 'Request failed',
        detail: error.message,
        retryable: true,
      };
  }
}
