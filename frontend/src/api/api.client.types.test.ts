/**
 * test_api_client_types (Task 16.1).
 *
 * Compile-time contract between the client methods and the wire types. These
 * assertions are checked by `tsc -b` (part of `npm run build`), so a type
 * drift fails the BUILD, not just the test run. `vitest` also runs the file so
 * the check shows up in the test report.
 */
import { describe, expect, expectTypeOf, it } from 'vitest';
import { api } from './client';
import { useFixRetest, useFixRetestForPair, useGraph } from './hooks';
import type {
  EventsView,
  EvidenceView,
  ExecutionDetail,
  ExecutionRef,
  FixRetestComparison,
  FixRetestRequest,
  GraphView,
  NotEquivalentErrorBody,
  ResponseTypes,
  RunManifest,
  ScenarioRunRequest,
  VerdictView,
} from './types';

type Resolved<F extends (...args: never[]) => Promise<unknown>> = Awaited<
  ReturnType<F>
>;

describe('test_api_client_types', () => {
  it('each client method resolves to the wire type of its endpoint', () => {
    expectTypeOf<Resolved<typeof api.health>>().toEqualTypeOf<
      ResponseTypes['GET /health']
    >();
    expectTypeOf<
      Resolved<typeof api.runScenario>
    >().toEqualTypeOf<ExecutionRef>();
    expectTypeOf<
      Resolved<typeof api.execution>
    >().toEqualTypeOf<ExecutionDetail>();
    expectTypeOf<Resolved<typeof api.verdict>>().toEqualTypeOf<VerdictView>();
    expectTypeOf<Resolved<typeof api.evidence>>().toEqualTypeOf<EvidenceView>();
    expectTypeOf<Resolved<typeof api.manifest>>().toEqualTypeOf<RunManifest>();
    expectTypeOf<Resolved<typeof api.graph>>().toEqualTypeOf<GraphView>();
    expectTypeOf<Resolved<typeof api.events>>().toEqualTypeOf<EventsView>();
    expectTypeOf<
      Resolved<typeof api.fixRetest>
    >().toEqualTypeOf<FixRetestComparison>();
    expectTypeOf<
      Resolved<typeof api.fixRetestById>
    >().toEqualTypeOf<FixRetestComparison>();
  });

  it('request bodies are typed', () => {
    expectTypeOf(api.runScenario)
      .parameter(0)
      .toEqualTypeOf<ScenarioRunRequest>();
    expectTypeOf(api.fixRetest).parameter(0).toEqualTypeOf<FixRetestRequest>();
    // @ts-expect-error impl must be 'buggy' | 'corrected'
    const bad: ScenarioRunRequest = { impl: 'nonsense' };
    void bad;
  });

  it('the comparison carries the server-computed retest fields', () => {
    expectTypeOf<
      FixRetestComparison['fix_retest_id']
    >().toEqualTypeOf<string>();
    expectTypeOf<
      FixRetestComparison['retest_outcome']
    >().toEqualTypeOf<string>();
    expectTypeOf<
      FixRetestComparison['retest_gate_reason']
    >().toEqualTypeOf<string>();
    expectTypeOf<
      FixRetestComparison['git_confirmed']
    >().toEqualTypeOf<boolean>();
    expectTypeOf<
      NotEquivalentErrorBody['error']['code']
    >().toEqualTypeOf<'not_equivalent'>();
  });

  it('hooks expose the same data types', () => {
    expectTypeOf(useGraph)
      .returns.toHaveProperty('data')
      .toEqualTypeOf<GraphView | undefined>();
    expectTypeOf(useFixRetest)
      .returns.toHaveProperty('data')
      .toEqualTypeOf<FixRetestComparison | undefined>();
    expectTypeOf(useFixRetestForPair)
      .returns.toHaveProperty('data')
      .toEqualTypeOf<FixRetestComparison | undefined>();
    expect(true).toBe(true);
  });
});
