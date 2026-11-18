import {
  useCreateFixRetest,
  useEvidence,
  useFixRetest,
  useVerdict,
} from '../api/hooks';
import { ApiError } from '../api/client';
import { asAlignment, asVerdict } from '../api/guards';
import type {
  EquivalenceView,
  EvidenceView,
  FixRetestComparison,
  VerdictView,
} from '../api/types';
import {
  AlignmentBadge,
  IdChip,
  LabNotice,
  ProvenanceSeal,
  VerdictBadge,
  trustFromFixEvidence,
} from '../design';
import { FIX_CASE_VALUES, FIX_EVIDENCE_STATUS_VALUES } from '../domain/types';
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
function explainDifference(a: Summary, b: Summary): string {
  const parts = [
    `Both runs reported “${a.reported}”${a.reported === b.reported ? '' : ` and “${b.reported}”`}.`,
    `In the buggy run the tool outcome was ${a.tools}, and the independent checker recorded ${a.observations}, giving ${a.verdict} and ${a.alignment}.`,
    `In the corrected run the tool outcome was ${b.tools}, and the independent checker recorded ${b.observations}, giving ${b.verdict} and ${b.alignment}.`,
  ];
  return parts.join(' ');
}

const show = (value: unknown): string =>
  typeof value === 'string' ? value : JSON.stringify(value);

/** Field-by-field manifest comparison exactly as the server returned it. */
function EquivalenceTable({ equivalence }: { equivalence: EquivalenceView }) {
  return (
    <div className="inv-tablewrap">
      <table className="inv-table" data-testid="equivalence-table">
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

/** A stored comparison (GET /fix-retest/{id}), displayed as stored. */
export function FixRetestView({ r }: { r: FixRetestComparison }) {
  const knownCase = FIX_CASE_VALUES.some((c) => c === r.fix_case);
  // Only a server-confirmed Git change is shown as verified; anything else,
  // including 'unverified' and unknown values, stays unverified.
  const verifiedGit = r.fix_evidence_status === 'verified_git';
  const knownStatus = FIX_EVIDENCE_STATUS_VALUES.some(
    (s) => s === r.fix_evidence_status,
  );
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
  return (
    <div data-testid="fix-retest">
      {r.before.is_fixture || r.after.is_fixture ? (
        <LabNotice kind="laboratory-fixture">
          {r.fixture_notice ??
            'Both runs come from a fixed laboratory scenario, not production traffic.'}
        </LabNotice>
      ) : null}
      <p className="inv-meta">
        Stored comparison{' '}
        <IdChip value={r.fix_retest_id} label="Fix retest id" />
      </p>
      <p>
        <ProvenanceSeal
          trust={trustFromFixEvidence(
            knownStatus && verifiedGit ? 'verified_git' : 'unverified',
          )}
          detail={
            verifiedGit
              ? 'Change confirmed from Git by the server'
              : 'No Git-verified change evidence. The comparison shows two stored runs, not proof of a code fix.'
          }
        />
      </p>
      <p data-testid="fix-reason">{r.reason}</p>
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
      <dl className="inv-dl">
        <dt>Fix case</dt>
        <dd>{knownCase ? r.fix_case.replace(/_/g, ' ') : r.fix_case}</dd>
        <dt>Fix evidence status</dt>
        <dd data-testid="fix-evidence-status">{r.fix_evidence_status}</dd>
        <dt>Source changed</dt>
        <dd data-testid="source-changed">
          {r.source_changed
            ? 'Yes: the source digests differ'
            : 'No: the source digests are identical'}
        </dd>
        <dt>Git confirmed</dt>
        <dd>
          {r.git_confirmed
            ? 'Yes, confirmed by the server'
            : 'No Git confirmation'}
        </dd>
        <dt>Claimed change reference</dt>
        <dd>{r.claimed_change_reference ?? 'none supplied'}</dd>
        <dt>Re-test outcome</dt>
        <dd data-testid="retest-outcome">
          {r.retest_outcome}{' '}
          <span className="inv-meta">({r.retest_gate_reason})</span>
        </dd>
        <dt>Comparable runs</dt>
        <dd>
          {r.equivalence_ok
            ? 'Yes: same task, contract, inputs, fault configuration and seed'
            : 'No: inputs differ, so the comparison is not like for like'}
        </dd>
      </dl>
      <EquivalenceTable equivalence={r.equivalence} />
    </div>
  );
}

/** The explicit action and the stored result for one pair of executions. */
function FixRetestSection({
  buggyId,
  correctedId,
  fixRetestId,
  onCreated,
}: {
  buggyId: string;
  correctedId: string;
  fixRetestId: string | null;
  onCreated: (fixRetestId: string) => void;
}) {
  // POSTs only from the button below; the stored comparison is then read by id.
  const create = useCreateFixRetest();
  const stored = useFixRetest(fixRetestId);
  const submit = () =>
    create.mutate(
      { before_execution_id: buggyId, after_execution_id: correctedId },
      { onSuccess: (r) => onCreated(r.fix_retest_id) },
    );
  const mismatch =
    create.error instanceof ApiError && create.error.kind === 'not_equivalent'
      ? create.error
      : null;
  return (
    <>
      <h3>Fix re-test comparison</h3>
      {fixRetestId === null ? (
        <>
          <p className="inv-meta">
            Comparing stores a record of this pair. It runs only when you ask.
          </p>
          <button
            type="button"
            className="inv-button"
            onClick={submit}
            disabled={create.isPending}
            data-testid="compare-runs"
          >
            {create.isPending
              ? 'Comparing runs…'
              : 'Compare Buggy and Corrected runs'}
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
        <FixRetestView r={stored.data} />
      )}
    </>
  );
}

export function Difference({
  buggyId,
  correctedId,
  fixRetestId = null,
  onFixRetestCreated = () => undefined,
}: {
  buggyId: string;
  correctedId: string;
  fixRetestId?: string | null;
  onFixRetestCreated?: (fixRetestId: string) => void;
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
      <h2 id="diff-h">What changed between the runs</h2>
      <p data-testid="difference-text">{explainDifference(a, b)}</p>
      <div className="inv-tablewrap">
        <table className="inv-table">
          <caption>
            Current verdicts of two stored executions (from persisted evidence)
          </caption>
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Buggy</th>
              <th scope="col">Corrected</th>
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
                {aa ? <AlignmentBadge alignment={aa} size="sm" /> : a.alignment}
              </td>
              <td>
                {ba ? <AlignmentBadge alignment={ba} size="sm" /> : b.alignment}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <FixRetestSection
        buggyId={buggyId}
        correctedId={correctedId}
        fixRetestId={fixRetestId}
        onCreated={onFixRetestCreated}
      />
    </section>
  );
}
