/** Hash route of a stored comparison: `#/compare/<fix_retest_id>`. */
export const COMPARE_ROUTE_PREFIX = '#/compare/';

/** The id in `#/compare/<id>`, or null when the hash is not a compare route. */
export function compareIdFromHash(hash: string): string | null {
  if (!hash.startsWith(COMPARE_ROUTE_PREFIX)) return null;
  const id = decodeURIComponent(hash.slice(COMPARE_ROUTE_PREFIX.length));
  return id.length > 0 ? id : null;
}
