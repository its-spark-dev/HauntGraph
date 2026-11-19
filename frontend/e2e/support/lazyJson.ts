import { readFileSync } from 'node:fs';

/**
 * JSON file named by an environment variable, read on FIRST property access
 * (inside a test or hook), never at module load. This lets
 * `playwright test --list` collect specs without the servers or seed files.
 */
export function lazyJson<T extends object>(envName: string): T {
  let cached: T | undefined;
  const load = (): T =>
    (cached ??= JSON.parse(
      readFileSync(process.env[envName] ?? '', 'utf8'),
    ) as T);
  return new Proxy({} as T, {
    get: (_t, key) => Reflect.get(load(), key),
    has: (_t, key) => Reflect.has(load(), key),
    ownKeys: () => Reflect.ownKeys(load()),
    getOwnPropertyDescriptor: (_t, key) => {
      const d = Reflect.getOwnPropertyDescriptor(load(), key);
      return d ? { ...d, configurable: true } : undefined;
    },
  });
}
