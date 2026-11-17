import type {
  EventsView,
  EvidenceView,
  ExecutionDetail,
  ExecutionRef,
  FixRetestComparison,
  FixRetestRequest,
  GraphView,
  RunManifest,
  ScenarioRunRequest,
  VerdictView,
} from './types';

/** Backend origin. Override with VITE_API_BASE_URL; default is the dev backend. */
export const API_BASE_URL: string =
  (import.meta.env?.VITE_API_BASE_URL as string | undefined) ??
  'http://localhost:8000';

/** The single scenario the backend serves. */
export const PHANTOM_SCENARIO = 'phantom_success';

export type ApiFailureKind =
  | 'backend_unavailable'
  | 'rate_limited'
  | 'at_capacity'
  | 'request_too_large'
  | 'storage_full'
  | 'not_found'
  | 'validation'
  | 'server'
  | 'unexpected';

/** Every failure of an API call, with the server's code when it sent one. */
export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string | null;
  readonly retryAfterSeconds: number | null;
  readonly kind: ApiFailureKind;

  constructor(init: {
    message: string;
    status: number | null;
    code: string | null;
    retryAfterSeconds?: number | null;
  }) {
    super(init.message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
    this.kind = classify(init.status, init.code);
  }
}

export function classify(
  status: number | null,
  code: string | null,
): ApiFailureKind {
  if (status === null) return 'backend_unavailable';
  if (status === 429 || code === 'rate_limited') return 'rate_limited';
  if (code === 'demo_storage_full') return 'storage_full';
  if (status === 503 && code === 'at_capacity') return 'at_capacity';
  if (status === 413 || code === 'request_too_large')
    return 'request_too_large';
  if (status === 404) return 'not_found';
  if (status === 400 || status === 422) return 'validation';
  if (status >= 500) return 'server';
  return 'unexpected';
}

function parseRetryAfter(value: string | null): number | null {
  if (value === null) return null;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

async function request<T>(
  path: string,
  init?: { method?: 'GET' | 'POST'; body?: unknown; signal?: AbortSignal },
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: init?.method ?? 'GET',
      headers:
        init?.body === undefined
          ? { Accept: 'application/json' }
          : { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: init?.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init?.signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') {
      throw cause;
    }
    throw new ApiError({
      message: 'The HauntGraph backend could not be reached.',
      status: null,
      code: null,
    });
  }

  if (!response.ok) {
    let code: string | null = null;
    let message = `Request failed with HTTP ${response.status}.`;
    try {
      const body = (await response.json()) as {
        error?: { code?: unknown; message?: unknown };
      };
      if (typeof body.error?.code === 'string') code = body.error.code;
      if (typeof body.error?.message === 'string') message = body.error.message;
    } catch {
      // Non-JSON error body (e.g. a proxy page): keep the generic message.
    }
    throw new ApiError({
      message,
      status: response.status,
      code,
      retryAfterSeconds: parseRetryAfter(response.headers.get('Retry-After')),
    });
  }
  return (await response.json()) as T;
}

const exec = (id: string) => `/executions/${encodeURIComponent(id)}`;

export const api = {
  health: (signal?: AbortSignal) =>
    request<{ status: string }>('/health', { signal }),
  runScenario: (body: ScenarioRunRequest) =>
    request<ExecutionRef>(
      `/scenarios/${encodeURIComponent(PHANTOM_SCENARIO)}/run`,
      { method: 'POST', body },
    ),
  execution: (id: string, signal?: AbortSignal) =>
    request<ExecutionDetail>(exec(id), { signal }),
  verdict: (id: string, signal?: AbortSignal) =>
    request<VerdictView>(`${exec(id)}/verdict`, { signal }),
  evidence: (id: string, signal?: AbortSignal) =>
    request<EvidenceView>(`${exec(id)}/evidence`, { signal }),
  manifest: (id: string, signal?: AbortSignal) =>
    request<RunManifest>(`${exec(id)}/manifest`, { signal }),
  graph: (id: string, signal?: AbortSignal) =>
    request<GraphView>(`${exec(id)}/graph`, { signal }),
  events: (id: string, signal?: AbortSignal) =>
    request<EventsView>(`${exec(id)}/events`, { signal }),
  fixRetest: (body: FixRetestRequest) =>
    request<FixRetestComparison>('/fix-retest', { method: 'POST', body }),
};
