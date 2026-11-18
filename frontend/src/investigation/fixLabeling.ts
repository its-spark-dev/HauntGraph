import type { GlyphSpec } from '../design';
import type { FixRetestComparison } from '../api/types';

/**
 * How a stored comparison is labeled. Derived ONLY from the server's own
 * fields (`fix_case`, `fix_evidence_status`, `git_confirmed`); nothing is
 * inferred, re-verified or upgraded here. A result is shown as verified only
 * when all three agree. Any other combination, including unknown values or a
 * contradiction between the fields, is shown as unverified.
 */
export type FixPresentationKind =
  | 'verified_git'
  | 'existing_impls_compared'
  | 'recorded_historical'
  | 'reexecution_no_new_fix'
  | 'inconsistent'
  | 'unrecognized';

export interface FixPresentation {
  kind: FixPresentationKind;
  /** True only for a server-confirmed Git development repair. */
  verified: boolean;
  /** Status word shown to the reader: `verified_git` or `unverified`. */
  statusText: 'verified_git' | 'unverified';
  heading: string;
  detail: string;
  /** Shape and mark differ between verified and unverified, so colour is never the only cue. */
  glyph: GlyphSpec;
}

const UNVERIFIED_GLYPH: GlyphSpec = {
  shape: 'square',
  mark: 'crack',
  dashed: true,
};

export function presentFix(
  r: Pick<
    FixRetestComparison,
    'fix_case' | 'fix_evidence_status' | 'git_confirmed'
  >,
): FixPresentation {
  const claimsVerified = r.fix_evidence_status === 'verified_git';
  const caseIsVerified = r.fix_case === 'verified_development_fix';
  if (claimsVerified && caseIsVerified && r.git_confirmed) {
    return {
      kind: 'verified_git',
      verified: true,
      statusText: 'verified_git',
      heading: 'Git-verified development repair',
      detail:
        'The server confirmed a Git change from the before commit to the after commit, and the source digests differ. This is the only comparison presented as a proven fix.',
      glyph: { shape: 'circle', mark: 'check', filled: true },
    };
  }
  if (claimsVerified || caseIsVerified) {
    return {
      kind: 'inconsistent',
      verified: false,
      statusText: 'unverified',
      heading: 'Not shown as verified: the stored fix fields disagree',
      detail:
        'The fix case, fix evidence status and Git confirmation do not agree with each other, so no fix is claimed.',
      glyph: UNVERIFIED_GLYPH,
    };
  }
  switch (r.fix_case) {
    case 'existing_impls_compared':
      return {
        kind: 'existing_impls_compared',
        verified: false,
        statusText: 'unverified',
        heading: 'Comparison of existing implementations (unverified)',
        detail:
          'Both implementations already existed when the runs were made. This compares two stored runs. It is not a live code edit and not proof that anyone fixed the code.',
        glyph: UNVERIFIED_GLYPH,
      };
    case 'recorded_historical':
      return {
        kind: 'recorded_historical',
        verified: false,
        statusText: 'unverified',
        heading: 'Historical recorded comparison (unverified)',
        detail:
          'Two previously recorded runs, replayed from storage. This is not a live run and not a live source edit.',
        glyph: UNVERIFIED_GLYPH,
      };
    case 'reexecution_no_new_fix':
      return {
        kind: 'reexecution_no_new_fix',
        verified: false,
        statusText: 'unverified',
        heading: 'Re-execution of the same implementation (no new fix)',
        detail:
          'The source digests are identical, so this retests the same code. It is a rerun, not a fix.',
        glyph: UNVERIFIED_GLYPH,
      };
    default:
      return {
        kind: 'unrecognized',
        verified: false,
        statusText: 'unverified',
        heading: 'Unrecognized fix case (unverified)',
        detail: `The server reported the fix case “${r.fix_case}”, which this view does not know. It is shown as unverified.`,
        glyph: UNVERIFIED_GLYPH,
      };
  }
}

/**
 * Whether a view shows records produced in this browser session (`live`) or
 * opened from storage (`recorded`). It is a property of how the page got the
 * record, never a claim about the stored data itself.
 */
export type Origin = 'live' | 'recorded';
