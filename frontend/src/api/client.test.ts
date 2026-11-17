import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, classify } from './client';
import { describeError } from './describeError';

function stubFetch(impl: () => Promise<Response>) {
  vi.stubGlobal('fetch', vi.fn(impl));
}
afterEach(() => vi.unstubAllGlobals());

const json = (status: number, body: unknown, headers: HeadersInit = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });

describe('api client failure mapping', () => {
  it('maps a network failure to backend_unavailable', async () => {
    stubFetch(() => Promise.reject(new TypeError('Failed to fetch')));
    const err = await api.execution('exe_1').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).kind).toBe('backend_unavailable');
    expect(describeError(err).title).toBe('Backend unavailable');
  });

  it('reads code, message and Retry-After from a 429', async () => {
    stubFetch(() =>
      Promise.resolve(
        json(
          429,
          { error: { code: 'rate_limited', message: 'slow down' } },
          { 'Retry-After': '7' },
        ),
      ),
    );
    const err = (await api
      .runScenario({ impl: 'buggy' })
      .catch((e: unknown) => e)) as ApiError;
    expect(err.kind).toBe('rate_limited');
    expect(err.retryAfterSeconds).toBe(7);
    expect(describeError(err).detail).toContain('7 seconds');
  });

  it.each([
    [503, 'at_capacity', 'at_capacity'],
    [503, 'demo_storage_full', 'storage_full'],
    [413, 'request_too_large', 'request_too_large'],
    [404, 'not_found', 'not_found'],
    [500, 'internal_error', 'server'],
  ] as const)('classifies %s %s as %s', (status, code, kind) => {
    expect(classify(status, code)).toBe(kind);
  });

  it('survives a non-JSON error body', async () => {
    stubFetch(() => Promise.resolve(new Response('<html>', { status: 502 })));
    const err = (await api
      .verdict('exe_1')
      .catch((e: unknown) => e)) as ApiError;
    expect(err.kind).toBe('server');
    expect(err.code).toBeNull();
  });
});
