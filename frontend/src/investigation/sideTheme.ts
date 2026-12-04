/**
 * Themed side caption, only when the stored data supports it: the before run
 * is a contradicted success claim (VIOLATION and OVERCLAIM), or the after run
 * is a confirmed outcome (VERIFIED and MATCH). Otherwise none (neutral name).
 */
export function sideTheme(
  phase: 'before' | 'after',
  verdict: string | null,
  alignment: string | null,
): string | null {
  if (
    phase === 'before' &&
    verdict === 'VIOLATION' &&
    alignment === 'OVERCLAIM'
  )
    return 'The phantom claim.';
  if (phase === 'after' && verdict === 'VERIFIED' && alignment === 'MATCH')
    return 'The verified outcome.';
  return null;
}
