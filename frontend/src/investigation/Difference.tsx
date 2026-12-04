import { useEffect, useRef } from 'react';
import {
  useCreateFixRetest,
  useEvidence,
  useExecution,
  useFixRetest,
  useVerdict,
} from '../api/hooks';
import { ApiError } from '../api/client';
import { describeError } from '../api/describeError';
import { asAlignment, asVerdict } from '../api/guards';
import type {
  ClockBacking,
  EquivalenceView,
  ExecutionDetail,
  EvidenceView,
  FixRetestComparison,
  VerdictView,
} from '../api/types';
import {
  AlignmentBadge,
  GlyphSvg,
  IdChip,
  LabNotice,
  ProvenanceSeal,
  VerdictBadge,
  trustFromFixEvidence,
} from '../design';
import { announce } from './announcer';
import { Disclosure } from './Disclosure';
import { presentFix, type Origin } from './fixLabeling';
import { LabTimeBadge, OriginBadge } from './RunBadges';
import { EmptyNotice, ErrorNotice, LoadingNotice } from './StatusViews';

interface Summary {
  reported: string;
  tools: string;
  observations: string;
  verdict: string;
  alignment: string;
}

function summarize(e: EvidenceView, v: VerdictView): Summary {
  return {
    reported: e.claims.map((c) => c.reported_status).join(', ') || 'no claim',
    tools:
      e.tool_invocations
        .map((t) => `${t.tool_name} #${t.attempt_number} ${t.outcome}`)
        .join('; ') || 'none',
    observations:
      e.observations
        .map((o) => {
          const present = o.payload['present'];
          const seen =
            typeof present === 'boolean'
              ? `, expected record ${present ? 'present' : 'absent'}`
              : '';
          return `${o.observation_type}${seen}`;
        })
        .join('; ') || 'none',
    verdict: v.current_verdict?.verdict ?? 'none',
    alignment: v.current_alignment?.alignment ?? 'none',
  };
}

/** Sentence assembled only from stored fields of the two executions. */
function explainDifference(
  a: Summary,
  b: Summary,
  [beforeName, afterName]: readonly [string, string],
): string {
  const parts = [
    `Both runs reported “${a.reported}”${a.reported === b.reported ? '' : ` and “${b.reported}”`}.`,
    `In the ${beforeName} run the tool outcome was ${a.tools}, and the independent checker recorded ${a.observations}, giving ${a.verdict} and ${a.alignment}.`,
    `In the ${afterName} run the tool outcome was ${b.tools}, and the independent checker recorded ${b.observations}, giving ${b.verdict} and ${b.alignment}.`,
  ];
  return parts.join(' ');
}

const show = (value: unknown): string =>
  typeof value === 'string' ? value : JSON.stringify(value);

/** Field-by-field manifest comparison exactly as the server returned it. */
function EquivalenceTable({ equivalence }: { equivalence: EquivalenceView }) {
  return (
    <div className="inv-tablewrap">
      <table
        className="inv-table inv-table--equiv"
        data-testid="equivalence-table"
      >
        <caption>
          Run manifest fields compared (source and implementation fields are
          excluded by the server)
        </caption>
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Before</th>
            <th scope="col">After</th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {equivalence.field_details.map((f) => (
            <tr key={f.field} data-match={f.matches ? 'true' : 'false'}>
              <th scope="row">
                <code>{f.field}</code>
              </th>
              <td>
                <code>{show(f.before)}</code>
              </td>
              <td>
                <code>{show(f.after)}</code>
              </td>
              <td>
                <strong>{f.matches ? 'Match' : 'Mismatch'}</strong>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * The server refused the comparison (409 not_equivalent). Shows which
 * manifest fields differ and nothing that looks like a result.
 */
export function NotEquivalentNotice({ error }: { error: ApiError }) {
  return (
    <div role="alert" className="inv-error" data-testid="not-equivalent">
      <p className="inv-error__title">
        <span aria-hidden="true">⚠ </span>
        Runs are not comparable
      </p>
      <p>
        {error.message}. No comparison was stored. A fix re-test needs the same
        task, contract, inputs, fault configuration and seed.
      </p>
      {error.equivalence ? (
        <EquivalenceTable equivalence={error.equivalence} />
      ) : null}
    </div>
  );
}

export interface ComparedExecutions {
  before?: ExecutionDetail;
  after?: ExecutionDetail;
}

const stamp = (value: string | null | undefined): string =>
  value ?? 'not recorded';

/** One side's verdict and alignment, exactly as stored in the comparison. */
function SideVerdict({
  title,
  side,
}: {
  title: string;
  side: FixRetestComparison['before'];
}) {
  const verdict = asVerdict(side.current_verdict?.verdict);
  const alignment = asAlignment(side.current_alignment?.alignment);
  return (
    <div className="inv-side" data-testid={`side-${title.toLowerCase()}`}>
      <p className="inv-subhead">{title}</p>
      <p>
        {verdict ? (
          <VerdictBadge verdict={verdict} size="sm" />
        ) : (
          (side.current_verdict?.verdict ?? 'No verdict')
        )}{' '}
        {alignment ? (
          <AlignmentBadge alignment={alignment} size="sm" />
        ) : (
          (side.current_alignment?.alignment ?? 'No alignment')
        )}
      </p>
    </div>
  );
}

/**
 * Whether the retest completed, as the server decided. Start and end are the
 * stored execution records; the outcome and reason are the server's gate.
 * Nothing here computes a verdict.
 */
function RetestCompletion({
  r,
  executions,
}: {
  r: FixRetestComparison;
  executions?: ComparedExecutions;
}) {
  return (
    <section
      className="inv-section"
      aria-labelledby="retest-h"
      data-testid="retest-completion"
    >
      <h4 id="retest-h" className="inv-subhead">
        Retest completion basis
      </h4>
      <p data-testid="retest-outcome">
        Server outcome for the after run: <strong>{r.retest_outcome}</strong>{' '}
        <span className="inv-meta">({r.retest_gate_reason})</span>
      </p>
      {executions?.before || executions?.after ? (
        <div className="inv-tablewrap">
          <table className="inv-table" data-testid="retest-times">
            <caption>
              Start and end as stored on each execution (logical time). An
              execution with no recorded end is not a completed retest.
            </caption>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Started</th>
                <th scope="col">Ended</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ['Before', executions.before],
                  ['After', executions.after],
                ] as const
              ).map(([label, e]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>
                    <code>{stamp(e?.start_ts)}</code>
                  </td>
                  <td>
                    <code>{e ? stamp(e.end_ts) : 'not loaded'}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

/** A stored comparison (GET /fix-retest/{id}), displayed as stored. */
export function FixRetestView({
  r,
  origin = 'recorded',
  executions,
}: {
  r: FixRetestComparison;
  /** `live` only when this page just created the comparison; opened from storage is `recorded`. */
  origin?: Origin;
  executions?: ComparedExecutions;
}) {
  const fix = presentFix(r);
  const side = (label: string, x: FixRetestComparison['before']) => (
    <tr>
      <th scope="row">{label}</th>
      <td>
        <IdChip value={x.execution_id} label={`${label} execution id`} />
      </td>
      <td>{x.implementation_version_label ?? 'unlabeled'}</td>
      <td>{x.current_verdict?.verdict ?? 'none'}</td>
      <td>{x.current_alignment?.alignment ?? 'none'}</td>
    </tr>
  );
  const clockBackings = [
    ...new Set(
      [
        executions?.before?.clock_backing,
        executions?.after?.clock_backing,
      ].filter((b): b is ClockBacking => b !== undefined),
    ),
  ];
  return (
    <div
      className="inv-fixretest"
      data-testid="fix-retest"
      data-fix-kind={fix.kind}
    >
      {r.before.is_fixture || r.after.is_fixture ? (
        <LabNotice
          kind="laboratory-fixture"
          detail={
            r.fixture_notice ??
            'Both runs come from a fixed laboratory scenario, not production traffic.'
          }
        >
          Both runs are fixture data.
        </LabNotice>
      ) : null}
      <p className="inv-badges">
        <OriginBadge origin={origin} />
        {clockBackings.map((b) => (
          <LabTimeBadge key={b} clockBacking={b} />
        ))}
      </p>
      <p className="inv-meta">
        {origin === 'live'
          ? 'Created in this session when you pressed Compare. '
          : 'Opened from storage. Nothing was run or created for this view. '}
        Stored comparison{' '}
        <IdChip value={r.fix_retest_id} label="Fix retest id" />
      </p>
      <section
        className="inv-fixcase"
        aria-labelledby="fixcase-h"
        data-testid="fix-case-panel"
        data-verified={fix.verified ? 'true' : 'false'}
      >
        <h4 id="fixcase-h" className="inv-fixcase__heading">
          <GlyphSvg decorative size={22} spec={fix.glyph} />{' '}
          <span data-testid="fix-case-heading">{fix.heading}</span>
        </h4>
        <p data-testid="fix-case-detail">{fix.detail}</p>
        {fix.verified ? (
          <p className="inv-meta" data-testid="git-not-behavioural-proof">
            Git evidence covers the source change only. It does not by itself
            show that the behaviour satisfies every contract: the After run and
            its verdict are the behavioural evidence.
          </p>
        ) : null}
        <p>
          <ProvenanceSeal
            trust={trustFromFixEvidence(fix.statusText)}
            detail={
              fix.verified
                ? 'Change confirmed from Git by the server'
                : 'No Git-verified change evidence. The comparison shows two stored runs, not proof of a code fix.'
            }
          />
        </p>
        {r.proof_requested_but_unverified ? (
          <p role="note" data-testid="proof-declined">
            <span aria-hidden="true">⚠ </span>A proven fix was requested, but
            the server could not verify it. The comparison is shown without
            proof.
          </p>
        ) : null}
      </section>
      <p data-testid="fix-reason">{r.reason}</p>
      <div className="inv-beforeafter" data-testid="before-after">
        <SideVerdict title="Before" side={r.before} />
        <span aria-hidden="true" className="inv-beforeafter__arrow">
          →
        </span>
        <SideVerdict title="After" side={r.after} />
      </div>
      <dl className="inv-dl">
        <dt>Fix case</dt>
        <dd data-testid="fix-case">{r.fix_case.replace(/_/g, ' ')}</dd>
        <dt>Fix evidence status</dt>
        <dd data-testid="fix-evidence-status">{fix.statusText}</dd>
        <dt>Source changed</dt>
        <dd data-testid="source-changed">
          {r.source_changed
            ? 'Yes: the source digests differ'
            : 'No: the source digests are identical'}
        </dd>
        <dt>Git confirmed</dt>
        <dd data-testid="git-confirmed">
          {r.git_confirmed
            ? 'Yes, confirmed by the server'
            : 'No Git confirmation'}
        </dd>
        <dt>Claimed change reference</dt>
        <dd>{r.claimed_change_reference ?? 'none supplied'}</dd>
        <dt>Comparable runs</dt>
        <dd data-testid="equivalence-ok">
          {r.equivalence_ok
            ? 'Yes: same task, contract, inputs, fault configuration and seed'
            : 'No: inputs differ, so the comparison is not like for like'}
        </dd>
      </dl>
      <Disclosure
        testId="comparison-details"
        summary="Manifest equivalence, compared executions and retest completion (detail)"
      >
        <div className="inv-stack">
          <div className="inv-tablewrap">
            <table className="inv-table" data-testid="fix-retest-sides">
              <caption>The two compared executions, as stored</caption>
              <thead>
                <tr>
                  <th scope="col">Side</th>
                  <th scope="col">Execution</th>
                  <th scope="col">Implementation</th>
                  <th scope="col">Verdict</th>
                  <th scope="col">Alignment</th>
                </tr>
              </thead>
              <tbody>
                {side('Before', r.before)}
                {side('After', r.after)}
              </tbody>
            </table>
          </div>
          <RetestCompletion r={r} executions={executions} />
          <EquivalenceTable equivalence={r.equivalence} />
        </div>
      </Disclosure>
    </div>
  );
}

/** The explicit action and the stored result for one pair of executions. */
function FixRetestSection({
  buggyId,
  correctedId,
  fixRetestId,
  onCreated,
  origin,
  names: [beforeName, afterName],
}: {
  buggyId: string;
  correctedId: string;
  fixRetestId: string | null;
  onCreated: (fixRetestId: string) => void;
  origin: Origin;
  names: readonly [string, string];
}) {
  // POSTs only from the button below; the stored comparison is then read by id.
  const create = useCreateFixRetest();
  const stored = useFixRetest(fixRetestId);
  const beforeExecution = useExecution(buggyId);
  const afterExecution = useExecution(correctedId);
  // Pressing Compare replaces the button with the result, so focus would fall
  // to the page. Remember that this view created the comparison and move focus
  // to the result heading once it is loaded.
  const headingRef = useRef<HTMLHeadingElement>(null);
  const focusResult = useRef(false);
  const loadedId = stored.data?.fix_retest_id ?? null;
  const loadedHeading = stored.data ? presentFix(stored.data).heading : null;
  useEffect(() => {
    if (!loadedId) return;
    announce(`Fix re-test comparison loaded. ${loadedHeading ?? ''}`.trim());
    if (focusResult.current) {
      focusResult.current = false;
      headingRef.current?.focus();
    }
  }, [loadedId, loadedHeading]);
  const submit = () => {
    if (create.isPending) return;
    announce('Comparing runs.');
    create.mutate(
      { before_execution_id: buggyId, after_execution_id: correctedId },
      {
        onSuccess: (r) => {
          focusResult.current = true;
          onCreated(r.fix_retest_id);
        },
        onError: (error) => {
          const d = describeError(error);
          announce(`Comparison failed. ${d.title}. ${d.detail}`);
        },
      },
    );
  };
  const mismatch =
    create.error instanceof ApiError && create.error.kind === 'not_equivalent'
      ? create.error
      : null;
  return (
    <>
      <h3 ref={headingRef} tabIndex={-1}>
        Fix re-test comparison
      </h3>
      {fixRetestId === null ? (
        <>
          <p className="inv-meta">
            Comparing stores a record of this pair. It runs only when you ask.
          </p>
          <button
            type="button"
            className="inv-button inv-button--primary"
            onClick={submit}
            aria-disabled={create.isPending}
            data-testid="compare-runs"
          >
            {create.isPending
              ? 'Comparing runs…'
              : `Compare ${beforeName} and ${afterName} runs`}
          </button>
          {mismatch ? (
            <NotEquivalentNotice error={mismatch} />
          ) : create.isError ? (
            <ErrorNotice error={create.error} onRetry={submit} />
          ) : (
            <EmptyNotice>
              No comparison has been stored for this pair.
            </EmptyNotice>
          )}
        </>
      ) : stored.isError ? (
        <ErrorNotice
          error={stored.error}
          onRetry={() => void stored.refetch()}
        />
      ) : !stored.data ? (
        <LoadingNotice what="stored fix re-test comparison" />
      ) : (
        <FixRetestView
          r={stored.data}
          origin={origin}
          executions={{
            before: beforeExecution.data,
            after: afterExecution.data,
          }}
        />
      )}
    </>
  );
}

export function Difference({
  buggyId,
  correctedId,
  fixRetestId = null,
  onFixRetestCreated = () => undefined,
  origin = 'live',
  names = ['Buggy', 'Corrected'],
}: {
  /** The before (first) execution id. */
  buggyId: string;
  /** The after (second) execution id. */
  correctedId: string;
  fixRetestId?: string | null;
  onFixRetestCreated?: (fixRetestId: string) => void;
  /** `live` when this page created the comparison; `recorded` when it was opened from storage. */
  origin?: Origin;
  /** Column names for the before and after runs. */
  names?: readonly [string, string];
}) {
  const bugE = useEvidence(buggyId);
  const bugV = useVerdict(buggyId);
  const corE = useEvidence(correctedId);
  const corV = useVerdict(correctedId);

  const failed = [bugE, bugV, corE, corV].find((q) => q.isError);
  if (failed) return <ErrorNotice error={failed.error} />;
  if (!bugE.data || !bugV.data || !corE.data || !corV.data) {
    return <LoadingNotice what="comparison evidence" />;
  }
  const [beforeName, afterName] = names;
  const a = summarize(bugE.data, bugV.data);
  const b = summarize(corE.data, corV.data);
  const av = asVerdict(a.verdict);
  const bv = asVerdict(b.verdict);
  const aa = asAlignment(a.alignment);
  const ba = asAlignment(b.alignment);

  return (
    <section
      className="inv-run"
      aria-labelledby="diff-h"
      data-testid="difference"
    >
      <h2 id="diff-h" tabIndex={-1}>
        What changed between the runs
      </h2>
      <p data-testid="difference-text">
        {explainDifference(a, b, [
          beforeName.toLowerCase(),
          afterName.toLowerCase(),
        ])}
      </p>
      <Disclosure
        testId="difference-table"
        summary="Field-by-field table of the two runs (detail)"
      >
        <div className="inv-tablewrap">
          <table className="inv-table">
            <caption>
              Current verdicts of two stored executions (from persisted
              evidence)
            </caption>
            <thead>
              <tr>
                <th scope="col">Field</th>
                <th scope="col">{beforeName}</th>
                <th scope="col">{afterName}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Agent reported</th>
                <td>{a.reported}</td>
                <td>{b.reported}</td>
              </tr>
              <tr>
                <th scope="row">Tool invocations</th>
                <td>{a.tools}</td>
                <td>{b.tools}</td>
              </tr>
              <tr>
                <th scope="row">Independent observations</th>
                <td>{a.observations}</td>
                <td>{b.observations}</td>
              </tr>
              <tr>
                <th scope="row">Current verdict</th>
                <td>
                  {av ? <VerdictBadge verdict={av} size="sm" /> : a.verdict}
                </td>
                <td>
                  {bv ? <VerdictBadge verdict={bv} size="sm" /> : b.verdict}
                </td>
              </tr>
              <tr>
                <th scope="row">Claim alignment</th>
                <td>
                  {aa ? (
                    <AlignmentBadge alignment={aa} size="sm" />
                  ) : (
                    a.alignment
                  )}
                </td>
                <td>
                  {ba ? (
                    <AlignmentBadge alignment={ba} size="sm" />
                  ) : (
                    b.alignment
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Disclosure>

      <FixRetestSection
        buggyId={buggyId}
        correctedId={correctedId}
        fixRetestId={fixRetestId}
        onCreated={onFixRetestCreated}
        origin={origin}
        names={names}
      />
    </section>
  );
}
