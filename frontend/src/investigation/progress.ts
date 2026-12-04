/**
 * Investigation progress (Phase 1, P0.2).
 *
 * A PURE function of data the page already holds from the API plus one real
 * UI fact (`exposed`). Nothing is stored between visits, so a fresh visit,
 * refresh, Back/Forward or a repeated run always starts from the current
 * query data. No stage is ever derived from a wall clock, a timer or
 * localStorage.
 *
 * Stage rules (a stage is `done` only when its rule holds):
 *  1. Case Opened        : a buggy/before execution exists on this page
 *                          (the run in this session, or the stored "before" run).
 *  2. Contradiction      : that execution's CURRENT alignment record from
 *                          GET /verdict is OVERCLAIM or UNDERCLAIM.
 *  3. Evidence Exposed   : the reader opened the Reveal Reality sequence or
 *                          inspected a stored record of that execution
 *                          (a real interaction, reported by the page).
 *  4. Repair Examined    : a before/after comparison (GET /fix-retest) has
 *                          loaded. It is called a Git-verified repair ONLY
 *                          when fix_case, fix_evidence_status and git_confirmed
 *                          all say so (see presentFix); otherwise it is a
 *                          comparison with an unverified source change.
 *  5. Outcome Verified   : the comparison's after run has current verdict
 *                          VERIFIED and the server's retest_outcome is VERIFIED.
 *
 * The first stage that is not done is `current`; later ones are `pending`.
 */
import type { FixRetestComparison } from '../api/types';
import { presentFix } from './fixLabeling';

export type StageId =
  | 'case_opened'
  | 'contradiction'
  | 'evidence_exposed'
  | 'repair_examined'
  | 'outcome_verified';

export type StageState = 'done' | 'current' | 'pending';

/** Where the data behind the stages came from. */
export type ProgressSource = 'session' | 'stored';

export interface ProgressInput {
  source: ProgressSource;
  /** A buggy / before execution exists on this page. */
  caseOpened: boolean;
  /** Current alignment of that execution from the API, or null when not loaded. */
  beforeAlignment: string | null;
  /** The reader opened Reveal Reality or inspected a record of that execution. */
  exposed: boolean;
  /** The loaded comparison, or null. */
  comparison: Pick<
    FixRetestComparison,
    | 'fix_case'
    | 'fix_evidence_status'
    | 'git_confirmed'
    | 'retest_outcome'
    | 'after'
  > | null;
}

export interface ProgressStage {
  id: StageId;
  number: number;
  /** Functional stage name (always shown). */
  title: string;
  /**
   * Themed lead title, set ONLY while the stage's real condition holds
   * (state `done`; stage 4 additionally only when Git-verified). Otherwise
   * null and the UI shows the functional name alone.
   */
  theme: string | null;
  state: StageState;
  /** Short text status, always printed (never colour only). */
  status: string;
  detail: string;
}

export const EMPTY_PROGRESS: ProgressInput = {
  source: 'session',
  caseOpened: false,
  beforeAlignment: null,
  exposed: false,
  comparison: null,
};

/**
 * Themed lead titles. Each applies only to a stage whose rule holds (`done`);
 * "Tracing the Exorcism" additionally requires a Git-verified repair per the
 * server fields (`presentFix(...).verified`), and "The Phantom Is Gone" is
 * stage 5's own rule (after VERIFIED and retest VERIFIED).
 */
const THEME: Record<StageId, (gitVerified: boolean) => string | null> = {
  case_opened: () => 'The Haunting Begins',
  contradiction: () => 'Phantom Detected',
  evidence_exposed: () => 'The Ghost Leaves Traces',
  repair_examined: (gitVerified) =>
    gitVerified ? 'Tracing the Exorcism' : null,
  outcome_verified: () => 'The Phantom Is Gone',
};

export function deriveProgress(input: ProgressInput): ProgressStage[] {
  const where =
    input.source === 'session' ? 'from this session' : 'stored record';
  const contradicted =
    input.beforeAlignment === 'OVERCLAIM' ||
    input.beforeAlignment === 'UNDERCLAIM';
  const fix = input.comparison ? presentFix(input.comparison) : null;
  const afterVerified =
    input.comparison !== null &&
    input.comparison.after.current_verdict?.verdict === 'VERIFIED' &&
    input.comparison.retest_outcome === 'VERIFIED';

  const done: boolean[] = [
    input.caseOpened,
    input.caseOpened && contradicted,
    input.caseOpened && input.exposed,
    input.comparison !== null,
    afterVerified,
  ];

  const contradictionPending = !input.caseOpened
    ? 'Waiting for a run.'
    : input.beforeAlignment === null
      ? 'Waiting for the independent verdict.'
      : `No contradiction recorded: the alignment is ${input.beforeAlignment}.`;

  const base: Omit<ProgressStage, 'state' | 'status' | 'number' | 'theme'>[] = [
    {
      id: 'case_opened',
      title: 'Case Opened',
      detail: input.caseOpened
        ? `An execution is open (${where}).`
        : 'No execution yet. Investigate the claim to open the case.',
    },
    {
      id: 'contradiction',
      title: 'Contradiction Detected',
      detail: done[1]
        ? `The independent verdict contradicts the claim: alignment ${input.beforeAlignment} (${where}).`
        : contradictionPending,
    },
    {
      id: 'evidence_exposed',
      title: 'Evidence Exposed',
      detail: done[2]
        ? 'You opened the Reveal Reality sequence or a stored record of this run.'
        : 'Open Reveal Reality, or inspect any stored record of this run.',
    },
    {
      id: 'repair_examined',
      title: fix
        ? fix.verified
          ? 'Repair Examined'
          : 'Comparison Examined (unverified source change)'
        : 'Repair Examined',
      detail: fix
        ? fix.verified
          ? `${fix.heading}: the server confirmed the source change in Git (${where}).`
          : `${fix.heading}. No Git-confirmed source change is claimed (${where}).`
        : 'Run the corrected scenario and compare, or open a stored comparison.',
    },
    {
      id: 'outcome_verified',
      title: 'Outcome Verified',
      detail: done[4]
        ? `The after run's independent verdict is VERIFIED and the retest outcome is VERIFIED (${where}).`
        : input.comparison
          ? `The after run is not verified: verdict ${input.comparison.after.current_verdict?.verdict ?? 'none'}, retest outcome ${input.comparison.retest_outcome}.`
          : 'Needs a comparison whose after run is independently verified.',
    },
  ];

  const firstOpen = done.indexOf(false);
  return base.map((s, i) => {
    const state: StageState = done[i]
      ? 'done'
      : i === firstOpen
        ? 'current'
        : 'pending';
    return {
      ...s,
      theme: done[i] ? THEME[s.id](fix?.verified === true) : null,
      number: i + 1,
      state,
      status:
        state === 'done' ? 'Done' : state === 'current' ? 'Next' : 'Not yet',
    };
  });
}
