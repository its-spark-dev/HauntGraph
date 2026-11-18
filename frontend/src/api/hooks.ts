import { useMutation, useQuery, type QueryClient } from '@tanstack/react-query';
import { ApiError, api } from './client';
import type { FixRetestRequest, ScenarioRunRequest } from './types';

/** Do not retry client errors or capacity/rate rejections; retry transient ones once. */
function retryPolicy(failures: number, error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  if (error.kind === 'backend_unavailable' || error.kind === 'server') {
    return failures < 1;
  }
  return false;
}

const common = { retry: retryPolicy, staleTime: 30_000 } as const;

/**
 * Cache keys. Every execution sub-resource lives under `['execution', id, …]`,
 * so one `invalidateQueries({ queryKey: queryKeys.execution(id) })` covers all
 * of them, and components asking for the same sub-resource share one request.
 */
export const queryKeys = {
  execution: (id: string) => ['execution', id] as const,
  verdict: (id: string) => ['execution', id, 'verdict'] as const,
  evidence: (id: string) => ['execution', id, 'evidence'] as const,
  manifest: (id: string) => ['execution', id, 'manifest'] as const,
  graph: (id: string) => ['execution', id, 'graph'] as const,
  events: (id: string, asOfSeq?: number | null) =>
    asOfSeq == null
      ? (['execution', id, 'events'] as const)
      : (['execution', id, 'events', { asOfSeq }] as const),
  /** A stored comparison, by its `rtt_…` id. */
  fixRetest: (fixRetestId: string) => ['fix-retest', fixRetestId] as const,
};

/** Mark every cached sub-resource of one execution stale. */
export function invalidateExecution(client: QueryClient, id: string) {
  return client.invalidateQueries({ queryKey: queryKeys.execution(id) });
}

export function useExecution(id: string) {
  return useQuery({
    queryKey: queryKeys.execution(id),
    queryFn: ({ signal }) => api.execution(id, signal),
    ...common,
  });
}

export function useVerdict(id: string) {
  return useQuery({
    queryKey: queryKeys.verdict(id),
    queryFn: ({ signal }) => api.verdict(id, signal),
    ...common,
  });
}

export function useEvidence(id: string) {
  return useQuery({
    queryKey: queryKeys.evidence(id),
    queryFn: ({ signal }) => api.evidence(id, signal),
    ...common,
  });
}

export function useManifest(id: string) {
  return useQuery({
    queryKey: queryKeys.manifest(id),
    queryFn: ({ signal }) => api.manifest(id, signal),
    ...common,
  });
}

/** The evidence graph, exactly as the server derives it (GET …/graph). */
export function useGraph(id: string) {
  return useQuery({
    queryKey: queryKeys.graph(id),
    queryFn: ({ signal }) => api.graph(id, signal),
    ...common,
  });
}

export function useEvents(id: string, asOfSeq?: number | null) {
  return useQuery({
    queryKey: queryKeys.events(id, asOfSeq),
    queryFn: ({ signal }) => api.events(id, signal, asOfSeq),
    ...common,
  });
}

/** Starting a run creates a NEW execution, so there is nothing stale to refresh. */
export function useRunScenario() {
  return useMutation({
    mutationFn: (body: ScenarioRunRequest) => api.runScenario(body),
  });
}

/** Read a stored comparison by id (GET /fix-retest/{id}); disabled until an id exists. */
export function useFixRetest(fixRetestId: string | null) {
  return useQuery({
    queryKey: queryKeys.fixRetest(fixRetestId ?? ''),
    queryFn: ({ signal }) => api.fixRetestById(fixRetestId as string, signal),
    enabled: fixRetestId !== null,
    ...common,
  });
}

/**
 * Create the comparison of two stored executions (POST /fix-retest).
 * The POST stores a row, so it is a mutation that runs only when a user
 * action calls `mutate`: never on mount, remount, refocus or refetch. The UI
 * keeps the returned `fix_retest_id` and reads the comparison back with
 * `useFixRetest(id)` (GET /fix-retest/{id}).
 */
export function useCreateFixRetest() {
  return useMutation({
    mutationFn: (body: FixRetestRequest) => api.fixRetest(body),
  });
}
