import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { BACKEND_ENUM_REGISTRY } from './types';

const read = (rel: string) => readFileSync(resolve(process.cwd(), rel), 'utf8');

/** Parse `Name = Literal["a", "b"]` definitions (possibly multi-line). */
function parseLiterals(source: string): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  const re = /^(\w+)\s*=\s*Literal\[([\s\S]*?)\]/gm;
  for (const m of source.matchAll(re)) {
    out[m[1]] = [...m[2].matchAll(/"([^"]+)"/g)].map((v) => v[1]);
  }
  return out;
}

const enumsPy = parseLiterals(read('../backend/hauntgraph/models/enums.py'));
const gitVerifyPy = parseLiterals(
  read('../backend/hauntgraph/engine/git_verify.py'),
);
const backend = { ...enumsPy, ...gitVerifyPy };

describe('frontend vocabularies match backend closed enums', () => {
  it('parser found the expected backend definitions', () => {
    expect(Object.keys(enumsPy).length).toBeGreaterThanOrEqual(11);
    expect(gitVerifyPy.FixCase).toBeDefined();
  });

  it.each(Object.entries(BACKEND_ENUM_REGISTRY))(
    '%s equals backend values in order',
    (name, values) => {
      expect(backend[name], `backend has no ${name}`).toBeDefined();
      expect([...values]).toEqual(backend[name]);
    },
  );

  it('every backend enum in enums.py is mirrored in the frontend', () => {
    expect(Object.keys(BACKEND_ENUM_REGISTRY)).toEqual(
      expect.arrayContaining(Object.keys(enumsPy)),
    );
  });
});
