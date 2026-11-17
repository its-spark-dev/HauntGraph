import { useEvidence, useFixRetestForPair, useVerdict } from '../api/hooks';
import { asAlignment, asVerdict } from '../api/guards';
import type { EvidenceView, VerdictView } from '../api/types';
import {
  AlignmentBadge,
  IdChip,
  ProvenanceSeal,
  VerdictBadge,
  trustFromFixEvidence,
} from '../design';
import { FIX_CASE_VALUES, FIX_EVIDENCE_STATUS_VALUES } from '../domain/types';
import { ErrorNotice, LoadingNotice } from './StatusViews';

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

export function Difference({
  buggyId,
  correctedId,
}: {
  buggyId: string;
  correctedId: string;
}) {
  const bugE = useEvidence(buggyId);
  const bugV = useVerdict(buggyId);
  const corE = useEvidence(correctedId);
  const corV = useVerdict(correctedId);
  const retest = useFixRetestForPair(buggyId, correctedId);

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
  const r = retest.data;
  const knownCase = r && FIX_CASE_VALUES.some((c) => c === r.fix_case);
  const knownStatus =
    r && FIX_EVIDENCE_STATUS_VALUES.some((s) => s === r.fix_evidence_status);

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

      <h3>Fix re-test comparison</h3>
      {retest.isError ? (
        <ErrorNotice
          error={retest.error}
          onRetry={() => void retest.refetch()}
        />
      ) : !r ? (
        <LoadingNotice what="fix re-test comparison" />
      ) : (
        <div data-testid="fix-retest">
          <p>
            <ProvenanceSeal
              trust={trustFromFixEvidence(
                knownStatus && r.fix_evidence_status === 'verified_git'
                  ? 'verified_git'
                  : 'unverified',
              )}
              detail={
                r.fix_evidence_status === 'verified_git'
                  ? 'Change confirmed from Git by the server'
                  : 'No Git-verified change evidence. The comparison shows two stored runs, not proof of a code fix.'
              }
            />
          </p>
          <p data-testid="fix-reason">{r.reason}</p>
          <dl className="inv-dl">
            <dt>Fix case</dt>
            <dd>{knownCase ? r.fix_case.replace(/_/g, ' ') : r.fix_case}</dd>
            <dt>Re-test outcome</dt>
            <dd data-testid="retest-outcome">
              {r.retest_outcome}{' '}
              <span className="inv-meta">({r.retest_gate_reason})</span>
            </dd>
            <dt>Comparable runs</dt>
            <dd>
              {r.equivalence_ok
                ? 'Yes: same task, fault configuration and seed'
                : 'No: inputs differ, so the comparison is not like for like'}
            </dd>
            <dt>Before</dt>
            <dd>
              <IdChip
                value={r.before_execution_id}
                label="Before execution id"
              />
            </dd>
            <dt>After</dt>
            <dd>
              <IdChip value={r.after_execution_id} label="After execution id" />
            </dd>
          </dl>
        </div>
      )}
    </section>
  );
}
