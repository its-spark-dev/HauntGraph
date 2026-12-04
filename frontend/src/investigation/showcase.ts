import type { FixRetestComparison } from '../api/types';
import { presentFix } from './fixLabeling';

/**
 * The repair showcase renders only for a comparison the server itself
 * confirmed: fix_case, fix_evidence_status and git_confirmed all agree
 * (presentFix says `verified_git`). Everything else, including the unverified
 * control, gets no showcase.
 */
export function showcaseEligible(
  r: Pick<
    FixRetestComparison,
    'fix_case' | 'fix_evidence_status' | 'git_confirmed'
  >,
): boolean {
  return (
    presentFix(r).kind === 'verified_git' &&
    r.fix_case === 'verified_development_fix' &&
    r.fix_evidence_status === 'verified_git' &&
    r.git_confirmed === true
  );
}

/**
 * The documented Wave 17 case (KIRO_USAGE.md, docs/demo-arc.md): the before
 * run's change reference is commit 833f198 and the repair is commit 3f6643e.
 * This is a static note, not API data. It is shown only when the API's own
 * before change_reference starts with the documented before commit, so a
 * different verified comparison never inherits the Kiro story.
 */
export const DOCUMENTED_CASE = {
  beforeCommit: '833f198',
  repairCommit: '3f6643e',
} as const;

export function isDocumentedCase(
  beforeChangeReference: string | null | undefined,
): boolean {
  return (beforeChangeReference ?? '').startsWith(DOCUMENTED_CASE.beforeCommit);
}
