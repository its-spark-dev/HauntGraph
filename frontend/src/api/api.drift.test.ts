import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { PHANTOM_SCENARIO } from './client';
import {
  ENDPOINT_SCHEMAS,
  OPTIONAL_FIELDS,
  SCHEMA_FIELDS,
  UNUSED_ENDPOINTS,
  UNUSED_SCHEMAS,
  USED_ENDPOINTS,
} from './schemaFields';

interface Operation {
  requestBody?: {
    content?: { 'application/json'?: { schema?: { $ref?: string } } };
  };
  responses?: Record<
    string,
    { content?: { 'application/json'?: { schema?: { $ref?: string } } } }
  >;
}
interface Snapshot {
  paths: Record<string, Record<string, Operation>>;
  components: {
    schemas: Record<
      string,
      { properties?: Record<string, unknown>; required?: string[] }
    >;
  };
}

const snapshot = JSON.parse(
  readFileSync(
    resolve(process.cwd(), '../backend/openapi.snapshot.json'),
    'utf8',
  ),
) as Snapshot;

describe('API client matches backend/openapi.snapshot.json', () => {
  it.each(USED_ENDPOINTS)('endpoint %s exists', (endpoint) => {
    const [method, path] = endpoint.split(' ');
    expect(snapshot.paths[path], `snapshot has no path ${path}`).toBeDefined();
    expect(Object.keys(snapshot.paths[path])).toContain(method.toLowerCase());
  });

  it.each(Object.entries(SCHEMA_FIELDS))(
    'schema %s has exactly the frontend fields',
    (name, fields) => {
      const schema = snapshot.components.schemas[name];
      expect(schema, `snapshot has no schema ${name}`).toBeDefined();
      expect([...fields].sort()).toEqual(
        Object.keys(schema.properties ?? {}).sort(),
      );
    },
  );

  it('every snapshot endpoint is either used by the client or explicitly unused', () => {
    const inSnapshot = Object.entries(snapshot.paths)
      .flatMap(([path, ops]) =>
        Object.keys(ops).map((m) => `${m.toUpperCase()} ${path}`),
      )
      .sort();
    expect([...USED_ENDPOINTS, ...UNUSED_ENDPOINTS].sort()).toEqual(inSnapshot);
  });

  it('every snapshot schema is covered by the client or explicitly unused', () => {
    expect([...Object.keys(SCHEMA_FIELDS), ...UNUSED_SCHEMAS].sort()).toEqual(
      Object.keys(snapshot.components.schemas).sort(),
    );
  });

  it.each(Object.entries(ENDPOINT_SCHEMAS))(
    '%s uses the snapshot response/request schema',
    (endpoint, { response, request }) => {
      const [method, path] = endpoint.split(' ');
      const op = snapshot.paths[path][method.toLowerCase()];
      const ref = (s?: { $ref?: string }) => s?.$ref?.split('/').pop() ?? null;
      expect(
        ref(op.responses?.['200']?.content?.['application/json']?.schema),
      ).toBe(response);
      expect(ref(op.requestBody?.content?.['application/json']?.schema)).toBe(
        request ?? null,
      );
    },
  );

  it('no field the TS contract marks optional is required by the snapshot', () => {
    for (const [name, optional] of Object.entries(OPTIONAL_FIELDS)) {
      const required = snapshot.components.schemas[name].required ?? [];
      for (const field of optional) {
        expect(required, `${name}.${field}`).not.toContain(field);
      }
    }
  });

  it('every field the backend requires is required in the TS contract (listed)', () => {
    for (const [name, fields] of Object.entries(SCHEMA_FIELDS)) {
      for (const req of snapshot.components.schemas[name].required ?? []) {
        expect(fields, `${name}.${req}`).toContain(req);
        expect(OPTIONAL_FIELDS[name] ?? [], `${name}.${req}`).not.toContain(
          req,
        );
      }
    }
  });

  it('the scenario the client runs is the one the backend declares', () => {
    const source = readFileSync(
      resolve(
        process.cwd(),
        '../backend/hauntgraph/orchestration/phantom_success_slice.py',
      ),
      'utf8',
    );
    expect(source).toContain(`SCENARIO = "${PHANTOM_SCENARIO}"`);
  });
});
