import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { PHANTOM_SCENARIO } from './client';
import { SCHEMA_FIELDS, USED_ENDPOINTS } from './schemaFields';

interface Snapshot {
  paths: Record<string, Record<string, unknown>>;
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

  it('every field the backend requires is required in the TS contract (listed)', () => {
    for (const [name, fields] of Object.entries(SCHEMA_FIELDS)) {
      for (const req of snapshot.components.schemas[name].required ?? []) {
        expect(fields, `${name}.${req}`).toContain(req);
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
