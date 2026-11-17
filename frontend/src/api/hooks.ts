import { useMutation, useQuery } from '@tanstack/react-query';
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

export const queryKeys = {
  execution: (id: string) => ['execution', id] as const,
  verdict: (id: string) => ['execution', id, 'verdict'] as const,
  evidence: (id: string) => ['execution', id, 'evidence'] as const,
  manifest: (id: string) => ['execution', id, 'manifest'] as const,
  graph: (id: string) => ['execution', id, 'graph'] as const,
  events: (id: string) => ['execution', id, 'events'] as const,
  fixRetest: (before: string, after: string) =>
    ['fix-retest', before, after] as const,
};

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

export function useGraph(id: string) {
  return useQuery({
    queryKey: queryKeys.graph(id),
    queryFn: ({ signal }) => api.graph(id, signal),
    ...common,
  });
}

export function useEvents(id: string) {
  return useQuery({
    queryKey: queryKeys.events(id),
    queryFn: ({ signal }) => api.events(id, signal),
    ...common,
  });
}

export function useRunScenario() {
  return useMutation({
    mutationFn: (body: ScenarioRunRequest) => api.runScenario(body),
  });
}

/** Comparison of two stored executions; enabled only when both ids exist. */
export function useFixRetest(
  before: string | null,
  after: string | null,
  request?: Pick<FixRetestRequest, 'claimed_change_reference' | 'prove_fix'>,
) {
  return useQuery({
    queryKey: queryKeys.fixRetest(before ?? '', after ?? ''),
    queryFn: () =>
      api.fixRetest({
        before_execution_id: before as string,
        after_execution_id: after as string,
        ...request,
      }),
    enabled: before !== null && after !== null,
    ...common,
  });
}
