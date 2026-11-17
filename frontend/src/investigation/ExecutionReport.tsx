import { Suspense, lazy, useId, useMemo, useState } from 'react';
import {
  useEvents,
  useEvidence,
  useExecution,
  useGraph,
  useManifest,
  useVerdict,
} from '../api/hooks';
import {
  asAlignment,
  asClassification,
  asObservationStatus,
  asObservationType,
  asToolOutcome,
  asVerdict,
} from '../api/guards';
import type {
  EvidenceView,
  ObservationView,
  ToolInvocationView,
  VerdictView,
} from '../api/types';
import {
  AlignmentBadge,
  ClaimOutcomePanels,
  EvidenceClassTag,
  IdChip,
  LabNotice,
  ProvenanceSeal,
  StateBadge,
  VerdictBadge,
  alignmentEffect,
  effectClass,
} from '../design';
import { EmptyNotice, ErrorNotice, LoadingNotice } from './StatusViews';
import { KIND_LABEL, indexEvidence } from './evidenceIndex';
import { EvidenceInspector } from './EvidenceInspector';
import { EventTimeline } from './EventTimeline';

const EvidenceGraph = lazy(() => import('./EvidenceGraph'));

export type RunLabel = 'Buggy' | 'Corrected';

/** Explicit, text-only wording of a reported status; unknown values are shown verbatim. */
function reportedText(status: string): string {
  return status.replace(/_/g, ' ').toUpperCase();
}

function SpectralReveal({ verdict }: { verdict: VerdictView }) {
  const alignment = asAlignment(verdict.current_alignment?.alignment);
  const verdictValue = asVerdict(verdict.current_verdict?.verdict);
  if (!alignment || !verdictValue) {
    return (
      <section
        className="inv-spectral"
        aria-labelledby={`spectral-none-${verdict.execution_id}`}
        data-testid="spectral-reveal"
        data-alignment="none"
      >
        <h3 id={`spectral-none-${verdict.execution_id}`}>Spectral reveal</h3>
        <EmptyNotice>
          No alignment has been recorded for this execution yet.
        </EmptyNotice>
      </section>
    );
  }
  const perCondition = verdict.current_verdict?.per_condition ?? {};
  const unmet = Object.entries(perCondition).filter(
    ([, result]) => result !== 'SATISFIED',
  );
  const headingId = `spectral-${verdict.execution_id}`;
  const explanation: Record<typeof alignment, string> = {
    OVERCLAIM:
      'The agent reported success, but independent evidence does not support it. The reported outcome is a phantom: nothing verified stands behind it.',
    UNDERCLAIM:
      'The agent reported less than the independent evidence shows was achieved.',
    MATCH:
      'No verified mismatch: the reported outcome and the independent verdict agree.',
    NOT_ASSESSABLE:
      'Insufficient or pending verification: the report cannot be compared to the evidence yet.',
  };
  return (
    <section
      className={`inv-spectral ${effectClass(alignmentEffect[alignment])}`}
      aria-labelledby={headingId}
      data-testid="spectral-reveal"
      data-alignment={alignment}
    >
      <h3 id={headingId}>Spectral reveal</h3>
      <p className="inv-spectral__lead">
        <AlignmentBadge alignment={alignment} size="lg" />{' '}
        <span data-testid="alignment-text">{alignment}</span>
      </p>
      <p>{explanation[alignment]}</p>
      {unmet.length > 0 ? (
        <>
          <p className="inv-subhead">Unmet contract conditions</p>
          <ul className="inv-list">
            {unmet.map(([conditionId, result]) => {
              const findings = verdict.execution_findings.filter(
                (f) => f.condition_id === conditionId,
              );
              return (
                <li key={conditionId} data-testid="unmet-condition">
                  <IdChip value={conditionId} label="Condition id" />{' '}
                  <strong>{result}</strong>
                  {findings.map((f) => (
                    <div key={f.id} className="inv-indent">
                      Finding <IdChip value={f.id} label="Finding id" />:{' '}
                      {f.note}
                      {f.observation_ids.map((oid) => (
                        <span key={oid}>
                          {' '}
                          from observation{' '}
                          <IdChip value={oid} label="Observation id" />
                        </span>
                      ))}
                    </div>
                  ))}
                </li>
              );
            })}
          </ul>
        </>
      ) : null}
      <p className="inv-meta">
        Alignment record{' '}
        <IdChip
          value={verdict.current_alignment?.id ?? ''}
          label="Alignment record id"
        />
      </p>
    </section>
  );
}

function ToolInvocations({ items }: { items: ToolInvocationView[] }) {
  const hid = useId();
  return (
    <section aria-labelledby={hid} className="inv-section">
      <h3 id={hid}>Tool invocations (agent-side events)</h3>
      {items.length === 0 ? (
        <EmptyNotice>No tool invocations were recorded.</EmptyNotice>
      ) : (
        <div className="inv-tablewrap">
          <table className="inv-table" data-testid="tool-invocations">
            <thead>
              <tr>
                <th scope="col">Tool</th>
                <th scope="col">Attempt</th>
                <th scope="col">Outcome</th>
                <th scope="col">Id</th>
              </tr>
            </thead>
            <tbody>
              {items.map((t) => {
                const outcome = asToolOutcome(t.outcome);
                return (
                  <tr key={t.id}>
                    <td>
                      <code>{t.tool_name}</code>
                    </td>
                    <td>{t.attempt_number}</td>
                    <td>
                      {outcome ? (
                        <StateBadge
                          state={{ domain: 'toolOutcome', value: outcome }}
                          size="sm"
                        />
                      ) : (
                        t.outcome
                      )}
                    </td>
                    <td>
                      <IdChip value={t.id} label="Tool invocation id" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ObservationCard({
  o,
  onInspect,
}: {
  o: ObservationView;
  onInspect: (id: string) => void;
}) {
  const type = asObservationType(o.observation_type);
  const status = asObservationStatus(o.status);
  const cls = asClassification(o.classification);
  const verified = o.provenance.verified;
  return (
    <li className="inv-card" data-testid="observation">
      <div className="inv-card__row">
        <strong>{o.source}</strong>
        {type ? (
          <StateBadge
            state={{ domain: 'observationType', value: type }}
            size="sm"
          />
        ) : (
          <span>{o.observation_type}</span>
        )}
        {status ? (
          <StateBadge
            state={{ domain: 'observationStatus', value: status }}
            size="sm"
          />
        ) : null}
        {cls ? <EvidenceClassTag classification={cls} /> : null}
      </div>
      <div className="inv-card__row">
        <ProvenanceSeal
          trust={verified ? 'verified' : 'unverified'}
          detail={
            verified
              ? 'Producer, source of truth and snapshot recorded'
              : 'Provenance not verified'
          }
        />
      </div>
      <dl className="inv-dl">
        <dt>Observation</dt>
        <dd>
          <IdChip value={o.id} label="Observation id" />
        </dd>
        <dt>Condition</dt>
        <dd>
          {o.condition_id ? (
            <IdChip value={o.condition_id} label="Condition id" />
          ) : (
            'none'
          )}
        </dd>
        <dt>Producer</dt>
        <dd>{o.provenance.producer_id ?? 'not recorded'}</dd>
        <dt>Source of truth</dt>
        <dd>{o.provenance.source_of_truth_id ?? 'not recorded'}</dd>
        <dt>Snapshot</dt>
        <dd>{o.provenance.snapshot_id ?? 'not recorded'}</dd>
        <dt>Timestamp</dt>
        <dd>{o.timestamp_trusted ? 'trusted' : 'untrusted'}</dd>
      </dl>
      <button
        type="button"
        className="inv-button inv-button--quiet"
        onClick={() => onInspect(o.id)}
      >
        Inspect observation {o.id.slice(-6)}
      </button>
    </li>
  );
}

function Observations({
  items,
  onInspect,
}: {
  items: ObservationView[];
  onInspect: (id: string) => void;
}) {
  const hid = useId();
  return (
    <section aria-labelledby={hid} className="inv-section">
      <h3 id={hid}>Observations (independent checks)</h3>
      {items.length === 0 ? (
        <EmptyNotice>No independent observations were recorded.</EmptyNotice>
      ) : (
        <ul className="inv-cards">
          {items.map((o) => (
            <ObservationCard key={o.id} o={o} onInspect={onInspect} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Findings({
  evidence,
  onInspect,
}: {
  evidence: EvidenceView;
  onInspect: (id: string) => void;
}) {
  const hid = useId();
  return (
    <section aria-labelledby={hid} className="inv-section">
      <h3 id={hid}>Findings</h3>
      {evidence.findings.length === 0 ? (
        <EmptyNotice>No findings were recorded.</EmptyNotice>
      ) : (
        <ul className="inv-cards">
          {evidence.findings.map((f) => {
            const cls = asClassification(f.classification);
            return (
              <li key={f.id} className="inv-card" data-testid="finding">
                <div className="inv-card__row">
                  <strong>{f.kind.replace(/_/g, ' ')}</strong>
                  {cls ? <EvidenceClassTag classification={cls} /> : null}
                  <IdChip value={f.id} label="Finding id" />
                </div>
                <p>{f.note}</p>
                <p className="inv-meta">
                  Cites{' '}
                  {f.observation_ids.length === 0
                    ? 'no observations'
                    : f.observation_ids.map((id) => (
                        <IdChip key={id} value={id} label="Observation id" />
                      ))}
                </p>
                <button
                  type="button"
                  className="inv-button inv-button--quiet"
                  onClick={() => onInspect(f.id)}
                >
                  Inspect finding {f.id.slice(-6)}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function History({ verdict }: { verdict: VerdictView }) {
  const hid = useId();
  return (
    <section aria-labelledby={hid} className="inv-section">
      <h3 id={hid}>Evaluation history</h3>
      <p className="inv-meta">
        Only the row marked “Current” is this execution&apos;s verdict.
        Historical rows were superseded by a later evaluation and are kept as
        evidence of what was concluded then.
      </p>
      <div className="inv-tablewrap">
        <table className="inv-table" data-testid="evaluation-history">
          <thead>
            <tr>
              <th scope="col">Status</th>
              <th scope="col">Verdict</th>
              <th scope="col">Evaluated at</th>
              <th scope="col">Record</th>
            </tr>
          </thead>
          <tbody>
            {verdict.evaluation_history.map((h) => {
              const v = asVerdict(h.verdict);
              return (
                <tr
                  key={h.id}
                  data-current={h.is_current ? 'true' : 'false'}
                  className={h.is_current ? '' : 'inv-historical'}
                >
                  <td>
                    <strong>{h.is_current ? 'Current' : 'Historical'}</strong>
                  </td>
                  <td>
                    {v ? <VerdictBadge verdict={v} size="sm" /> : h.verdict}
                  </td>
                  <td>
                    <time dateTime={h.evaluation_time}>
                      {h.evaluation_time}
                    </time>
                  </td>
                  <td>
                    <IdChip value={h.id} label="Verdict record id" />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function ExecutionReport({
  executionId,
  label,
}: {
  executionId: string;
  label: RunLabel;
}) {
  const detail = useExecution(executionId);
  const verdict = useVerdict(executionId);
  const evidence = useEvidence(executionId);
  const manifest = useManifest(executionId);
  const graph = useGraph(executionId);
  const events = useEvents(executionId);
  const [selected, setSelected] = useState<string | null>(null);
  const base = useId();

  const index = useMemo(
    () =>
      indexEvidence(
        evidence.data,
        verdict.data?.current_verdict,
        verdict.data?.current_alignment,
        manifest.data,
      ),
    [evidence.data, verdict.data, manifest.data],
  );

  const failed = [detail, verdict, evidence].find((q) => q.isError);
  if (failed) {
    return (
      <ErrorNotice
        error={failed.error}
        onRetry={() => {
          void detail.refetch();
          void verdict.refetch();
          void evidence.refetch();
        }}
      />
    );
  }
  if (!detail.data || !verdict.data || !evidence.data) {
    return <LoadingNotice what={`${label.toLowerCase()} execution evidence`} />;
  }

  const d = detail.data;
  const v = verdict.data;
  const claim = evidence.data.claims[0];
  const verdictValue = asVerdict(v.current_verdict?.verdict);
  const selectedRecord = selected ? (index.get(selected) ?? null) : null;

  return (
    <article
      className="inv-run"
      aria-labelledby={`run-${executionId}`}
      data-testid={`report-${label.toLowerCase()}`}
    >
      <h2 id={`run-${executionId}`}>{label} implementation</h2>
      <p className="inv-meta">
        Execution <IdChip value={executionId} label="Execution id" />{' '}
        {d.implementation_version_label ? (
          <>
            version <code>{d.implementation_version_label}</code>
          </>
        ) : null}
      </p>
      {d.is_fixture ? (
        <LabNotice kind="laboratory-fixture">
          {d.fixture_notice ??
            'Generated by a fixed laboratory scenario, not production traffic.'}
        </LabNotice>
      ) : (
        <p className="inv-meta">Not marked as a laboratory fixture.</p>
      )}

      <ClaimOutcomePanels
        headingLevel={3}
        reported={{
          title: 'Agent reported',
          children: claim ? (
            <>
              <p className="inv-big" data-testid="reported-status">
                {reportedText(claim.reported_status)}
              </p>
              <p className="inv-meta">
                Untrusted self-report. Claim{' '}
                <IdChip value={claim.id} label="Claim id" />
              </p>
              <button
                type="button"
                className="inv-button inv-button--quiet"
                onClick={() => setSelected(claim.id)}
              >
                Inspect claim {claim.id.slice(-6)}
              </button>
            </>
          ) : (
            <EmptyNotice>No claim was recorded.</EmptyNotice>
          ),
        }}
        verified={{
          title: 'Independently verified',
          verdict: verdictValue ?? undefined,
          children: v.current_verdict ? (
            <>
              <p className="inv-big" data-testid="current-verdict">
                {v.current_verdict.verdict}
              </p>
              <p className="inv-meta">
                Current verdict record{' '}
                <IdChip
                  value={v.current_verdict.id}
                  label="Verdict record id"
                />
              </p>
              <button
                type="button"
                className="inv-button inv-button--quiet"
                onClick={() => setSelected(v.current_verdict?.id ?? null)}
              >
                Inspect verdict {v.current_verdict.id.slice(-6)}
              </button>
            </>
          ) : (
            <EmptyNotice>No verdict has been evaluated yet.</EmptyNotice>
          ),
        }}
      />

      <SpectralReveal verdict={v} />
      <ToolInvocations items={evidence.data.tool_invocations} />
      <Observations
        items={evidence.data.observations}
        onInspect={setSelected}
      />
      <Findings evidence={evidence.data} onInspect={setSelected} />
      <History verdict={v} />

      <section aria-labelledby={`${base}-inspect-h`} className="inv-section">
        <h3 id={`${base}-inspect-h`}>Evidence inspector</h3>
        <EvidenceInspector
          record={selectedRecord}
          kindLabel={selectedRecord ? KIND_LABEL[selectedRecord.kind] : null}
          manifestId={manifest.data?.id ?? null}
          onInspectManifest={() =>
            manifest.data?.id ? setSelected(manifest.data.id) : undefined
          }
        />
      </section>

      <section aria-labelledby={`${base}-graph-h`} className="inv-section">
        <h3 id={`${base}-graph-h`}>Evidence graph (proof of concept)</h3>
        {graph.isError ? (
          <ErrorNotice
            error={graph.error}
            onRetry={() => void graph.refetch()}
          />
        ) : !graph.data ? (
          <LoadingNotice what="evidence graph" />
        ) : (
          <Suspense fallback={<LoadingNotice what="graph renderer" />}>
            <EvidenceGraph
              graph={graph.data}
              selectedId={selected}
              onSelect={(id) => index.has(id) && setSelected(id)}
            />
          </Suspense>
        )}
      </section>

      <section aria-labelledby={`${base}-time-h`} className="inv-section">
        <h3 id={`${base}-time-h`}>Timeline</h3>
        {events.isError ? (
          <ErrorNotice
            error={events.error}
            onRetry={() => void events.refetch()}
          />
        ) : !events.data ? (
          <LoadingNotice what="timeline" />
        ) : (
          <EventTimeline
            events={events.data}
            selectedId={selected}
            onSelect={(id) => index.has(id) && setSelected(id)}
          />
        )}
      </section>
    </article>
  );
}
