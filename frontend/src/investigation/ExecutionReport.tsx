import {
  Suspense,
  lazy,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import {
  useEvents,
  useEvidence,
  useExecution,
  useGraph,
  useManifest,
  useVerdict,
} from '../api/hooks';
import {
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
  EvidenceClassTag,
  IdChip,
  LabNotice,
  ProvenanceSeal,
  StateBadge,
  VerdictBadge,
} from '../design';
import { announce } from './announcer';
import { ComparisonPanels } from './ComparisonPanels';
import type { Origin } from './fixLabeling';
import { LabTimeBadge, OriginBadge } from './RunBadges';
import { EmptyNotice, ErrorNotice, LoadingNotice } from './StatusViews';
import { indexEvidence } from './evidenceIndex';
import { EvidenceInspector } from './EvidenceInspector';
import { EventTimeline } from './EventTimeline';
import { deriveSpectral, reportedText } from './spectral/deriveSpectral';
import { Disclosure } from './Disclosure';
import { deriveKeyPath } from './keyPath';
import { ResultSummary } from './ResultSummary';
import { SpectralView } from './spectral/SpectralView';
import { EvidenceTrail } from './EvidenceTrail';

const EvidenceGraph = lazy(() => import('./EvidenceGraph'));

export type RunLabel = 'Buggy' | 'Corrected' | 'Before' | 'After';

function ToolInvocations({
  items,
  selectedId,
}: {
  items: ToolInvocationView[];
  selectedId: string | null;
}) {
  return (
    <section className="inv-section">
      <h4>Tool invocations (agent-side events)</h4>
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
                  <tr
                    key={t.id}
                    data-record-id={t.id}
                    aria-current={selectedId === t.id ? 'true' : undefined}
                  >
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
  selected,
}: {
  o: ObservationView;
  onInspect: (id: string) => void;
  selected: boolean;
}) {
  const type = asObservationType(o.observation_type);
  const status = asObservationStatus(o.status);
  const cls = asClassification(o.classification);
  const verified = o.provenance.verified;
  return (
    <li
      className="inv-card"
      data-testid="observation"
      data-record-id={o.id}
      aria-current={selected ? 'true' : undefined}
    >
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
  selectedId,
}: {
  items: ObservationView[];
  onInspect: (id: string) => void;
  selectedId: string | null;
}) {
  return (
    <section className="inv-section">
      <h4>Observations (independent checks)</h4>
      {items.length === 0 ? (
        <EmptyNotice>No independent observations were recorded.</EmptyNotice>
      ) : (
        <ul className="inv-cards">
          {items.map((o) => (
            <ObservationCard
              key={o.id}
              o={o}
              onInspect={onInspect}
              selected={selectedId === o.id}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function Findings({
  evidence,
  onInspect,
  selectedId,
}: {
  evidence: EvidenceView;
  onInspect: (id: string) => void;
  selectedId: string | null;
}) {
  return (
    <section className="inv-section">
      <h4>Findings</h4>
      {evidence.findings.length === 0 ? (
        <EmptyNotice>No findings were recorded.</EmptyNotice>
      ) : (
        <ul className="inv-cards">
          {evidence.findings.map((f) => {
            const cls = asClassification(f.classification);
            return (
              <li
                key={f.id}
                className="inv-card"
                data-testid="finding"
                data-record-id={f.id}
                aria-current={selectedId === f.id ? 'true' : undefined}
              >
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

function History({
  verdict,
  selectedId,
}: {
  verdict: VerdictView;
  selectedId: string | null;
}) {
  return (
    <section className="inv-section">
      <h4>Evaluation history</h4>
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
                  data-record-id={h.id}
                  aria-current={selectedId === h.id ? 'true' : undefined}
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

function maxIngestionSeq(e: EvidenceView): number {
  return Math.max(
    0,
    ...e.claims.map((c) => c.ingestion_seq),
    ...e.tool_invocations.map((t) => t.ingestion_seq),
    ...e.observations.map((o) => o.ingestion_seq),
  );
}

/**
 * Read-only historical view of the timeline: GET .../events?as_of_seq=N. It
 * changes only the timeline; it never edits anything.
 */
function AsOfControl({
  maxSeq,
  asOfSeq,
  onChange,
}: {
  maxSeq: number;
  asOfSeq: number | null;
  onChange: (seq: number | null) => void;
}) {
  const errId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [text, setText] = useState('');
  const [invalid, setInvalid] = useState(false);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const n = Number(text);
    if (text.trim() === '' || !Number.isInteger(n) || n < 0) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    onChange(n);
  };
  return (
    <form className="inv-asof" onSubmit={submit} data-testid="as-of-form">
      <label>
        Show timeline as of ingestion_seq (0 to {maxSeq}){' '}
        <input
          className="inv-input inv-input--short"
          ref={inputRef}
          type="text"
          inputMode="numeric"
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-invalid={invalid}
          aria-describedby={invalid ? errId : undefined}
        />
      </label>{' '}
      <button type="submit" className="inv-button inv-button--quiet">
        Show historical timeline
      </button>{' '}
      {asOfSeq !== null ? (
        <button
          type="button"
          className="inv-button inv-button--quiet"
          onClick={() => {
            setText('');
            onChange(null);
            // This button is removed by the change; keep focus in the form.
            inputRef.current?.focus();
          }}
        >
          Back to current timeline
        </button>
      ) : null}
      {invalid ? (
        <span id={errId} role="alert">
          Enter a whole number of 0 or more.
        </span>
      ) : null}
    </form>
  );
}

export function ExecutionReport({
  executionId,
  label,
  origin = 'live',
  onEngage,
  progressSlot,
  expertHeading = false,
}: {
  /** Render the "Expert views" heading (skip-link target) above the detail. */
  expertHeading?: boolean;
  executionId: string;
  label: RunLabel;
  /** The reader opened Reveal Reality or inspected a record of this run. */
  onEngage?: (executionId: string) => void;
  /** Investigation progress, drawn right under the claim and verdict panels. */
  progressSlot?: ReactNode;
  /** `live`: run in this session. `recorded`: opened from storage. */
  origin?: Origin;
}) {
  const detail = useExecution(executionId);
  const verdict = useVerdict(executionId);
  const evidence = useEvidence(executionId);
  const manifest = useManifest(executionId);
  const graph = useGraph(executionId);
  const [asOfSeq, setAsOfSeq] = useState<number | null>(null);
  const events = useEvents(executionId, asOfSeq);
  const [selected, setSelected] = useState<string | null>(null);
  // Focus handling: the control that made the selection, so Escape or the
  // inspector's Back button can return focus to it.
  const articleRef = useRef<HTMLElement>(null);
  const inspectorRef = useRef<HTMLDivElement>(null);
  const originRef = useRef<{ el: HTMLElement; key: string | null } | null>(
    null,
  );
  const [focusTick, setFocusTick] = useState(0);
  const [hasOrigin, setHasOrigin] = useState(false);
  const [spectralOn, setSpectralOn] = useState(true);

  const index = useMemo(
    () =>
      indexEvidence(
        evidence.data,
        verdict.data,
        manifest.data,
        detail.data,
        graph.data,
      ),
    [evidence.data, verdict.data, manifest.data, detail.data, graph.data],
  );

  const spectral = useMemo(
    () =>
      verdict.data && evidence.data
        ? deriveSpectral(verdict.data, evidence.data, graph.data)
        : null,
    [verdict.data, evidence.data, graph.data],
  );
  const spectralHighlight = useMemo(
    () =>
      spectral && spectralOn && spectral.presentation === 'mismatch'
        ? { nodes: spectral.highlightNodeIds, edges: spectral.highlightEdgeIds }
        : undefined,
    [spectral, spectralOn],
  );
  const keyPath = useMemo(
    () =>
      graph.data && evidence.data
        ? deriveKeyPath(graph.data, evidence.data, spectral)
        : null,
    [graph.data, evidence.data, spectral],
  );
  /** The one selection every view shares. */
  const select = useCallback(
    (id: string) => {
      setSelected(id);
      setFocusTick((n) => n + 1);
      // Inspecting the execution itself is not inspecting evidence.
      if (id !== executionId) onEngage?.(executionId);
    },
    [onEngage, executionId],
  );
  /** Remember the control that was pressed, unless it is inside the inspector. */
  const rememberOrigin = (target: EventTarget | null) => {
    if (!(target instanceof HTMLElement)) return;
    if (target.closest('[data-testid="inspector"]')) return;
    const el = target.closest<HTMLElement>(
      'button, a, input, [tabindex="0"], .react-flow__node',
    );
    if (!el) return;
    originRef.current = {
      el,
      key: el.dataset.id ?? el.getAttribute('aria-label'),
    };
    setHasOrigin(true);
  };
  const returnFocus = useCallback(() => {
    const o = originRef.current;
    if (!o) return;
    let el: HTMLElement | null = o.el.isConnected ? o.el : null;
    if (!el && o.key) {
      el =
        articleRef.current?.querySelector<HTMLElement>(
          `[data-id="${CSS.escape(o.key)}"]`,
        ) ?? null;
    }
    if (!el) return;
    // A node can briefly refuse focus while React Flow re-measures after a
    // selection change (it is not focusable until laid out). Retry on the next
    // frames until the element really has focus, then stop.
    let frames = 0;
    const attempt = () => {
      el.focus();
      if (document.activeElement === el || !el.isConnected || frames++ > 20)
        return;
      requestAnimationFrame(attempt);
    };
    attempt();
  }, []);
  // After a selection, bring the inspector into view and move focus to it.
  // The scroll is instant, so it is the same with or without reduced motion.
  useEffect(() => {
    if (focusTick === 0) return;
    const panel = inspectorRef.current;
    if (!panel) return;
    panel.scrollIntoView({ block: 'nearest', behavior: 'auto' });
    panel.focus({ preventScroll: true });
  }, [focusTick]);
  // Tell assistive technology the result when a run made in this session
  // finishes loading. Worded from the stored verdict, alignment and claim.
  const resultText =
    origin === 'live' && verdict.data && evidence.data
      ? `${label} result loaded. Verdict ${verdict.data.current_verdict?.verdict ?? 'none'}. Claim alignment ${verdict.data.current_alignment?.alignment ?? 'none'}. The agent reported ${evidence.data.claims[0] ? reportedText(evidence.data.claims[0].reported_status) : 'no claim'}.`
      : null;
  useEffect(() => {
    if (resultText) announce(resultText);
  }, [resultText]);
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
  const noEvidence =
    evidence.data.claims.length === 0 &&
    evidence.data.tool_invocations.length === 0 &&
    evidence.data.observations.length === 0 &&
    evidence.data.findings.length === 0;
  const selectedRecord = selected ? (index.get(selected) ?? null) : null;

  return (
    <article
      ref={articleRef}
      onPointerDownCapture={(e) => rememberOrigin(e.target)}
      onKeyDownCapture={(e) => {
        if (e.key === 'Enter' || e.key === ' ') rememberOrigin(e.target);
      }}
      className="inv-run"
      aria-labelledby={`run-${executionId}`}
      data-testid={`report-${label.toLowerCase()}`}
    >
      <div className="inv-runhead">
        <h2 id={`run-${executionId}`}>{label} implementation</h2>
        <p className="inv-badges" data-testid={`badges-${label.toLowerCase()}`}>
          <OriginBadge origin={origin} />
          <LabTimeBadge clockBacking={d.clock_backing} />
        </p>
      </div>
      {noEvidence ? (
        <div data-testid="no-evidence">
          <EmptyNotice>
            No evidence was recorded for this execution: no claim, tool
            invocation, observation or finding. Nothing can be verified from an
            empty record.
          </EmptyNotice>
        </div>
      ) : (
        <ResultSummary
          label={label}
          verdict={v}
          evidence={evidence.data}
          graph={graph.data}
        />
      )}
      <ComparisonPanels
        label={label}
        claim={claim}
        verdict={v}
        onInspect={select}
      />
      {progressSlot}
      <p className="inv-meta inv-idline">
        Execution <IdChip value={executionId} label="Execution id" />{' '}
        {d.implementation_version_label ? (
          <>
            version <code>{d.implementation_version_label}</code>
          </>
        ) : null}{' '}
        <button
          type="button"
          className="inv-button inv-button--quiet"
          onClick={() => select(executionId)}
        >
          Inspect execution {executionId.slice(-6)}
        </button>
      </p>
      {d.is_fixture ? (
        <LabNotice
          kind="laboratory-fixture"
          detail={
            d.fixture_notice ??
            'Generated by a fixed laboratory scenario, not production traffic.'
          }
        >
          Fixture data, not production traffic.
        </LabNotice>
      ) : (
        <p className="inv-meta">Not marked as a laboratory fixture.</p>
      )}

      {expertHeading ? (
        <h3 id="expert-views" tabIndex={-1} className="inv-expert-h">
          Expert views
        </h3>
      ) : null}
      {noEvidence ? null : (
        <EvidenceTrail
          label={label}
          evidence={evidence.data}
          verdict={v}
          onInspect={select}
          selectedId={selected}
        />
      )}
      {spectral ? (
        <SpectralView
          runLabel={label}
          onRevealed={() => onEngage?.(executionId)}
          model={spectral}
          graph={graph.data}
          active={spectralOn}
          onActiveChange={setSpectralOn}
          selectedId={selected}
          onInspect={select}
          isInspectable={(id) => index.has(id)}
        />
      ) : null}
      <Disclosure
        testId="evidence-records"
        summary={`Evidence records: ${evidence.data.tool_invocations.length} tool calls, ${evidence.data.observations.length} observations, ${evidence.data.findings.length} findings, ${v.evaluation_history.length} evaluations (detail)`}
      >
        <div className="inv-stack">
          <ToolInvocations
            items={evidence.data.tool_invocations}
            selectedId={selected}
          />
          <Observations
            items={evidence.data.observations}
            onInspect={select}
            selectedId={selected}
          />
          <Findings
            evidence={evidence.data}
            onInspect={select}
            selectedId={selected}
          />
          <History verdict={v} selectedId={selected} />
        </div>
      </Disclosure>

      <section className="inv-section">
        <h3>Evidence inspector</h3>
        <EvidenceInspector
          label={label}
          selectedId={selected}
          record={selectedRecord}
          index={index}
          manifestId={manifest.data?.id ?? null}
          onSelect={select}
          onInspectManifest={() =>
            manifest.data?.id ? select(manifest.data.id) : undefined
          }
          canReturn={hasOrigin}
          onReturn={returnFocus}
          panelRef={inspectorRef}
        />
      </section>

      <section className="inv-section">
        <h3>Evidence graph</h3>
        <p className="inv-sub">Every trace leads back to the evidence.</p>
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
              onSelect={select}
              highlight={spectralHighlight}
              keyPath={keyPath}
            />
          </Suspense>
        )}
      </section>

      <section className="inv-section" aria-label={`Timeline, ${label} run`}>
        <h3>Timeline</h3>
        <p className="inv-sub">Reconstruct the haunting, event by event.</p>
        <AsOfControl
          maxSeq={maxIngestionSeq(evidence.data)}
          asOfSeq={asOfSeq}
          onChange={setAsOfSeq}
        />
        {events.isError ? (
          <ErrorNotice
            error={events.error}
            onRetry={() => void events.refetch()}
          />
        ) : !events.data ? (
          <LoadingNotice what="timeline" />
        ) : (
          <>
            {events.data.as_of ? (
              <p className="inv-meta" data-testid="as-of-note" role="status">
                Historical view: only records with ingestion_seq at or before{' '}
                {events.data.as_of.seq}. Not shown because they cannot be placed
                in the past:{' '}
                {events.data.as_of.excluded_kinds.join(', ') || 'none'}. The
                graph, lists and inspector still show the current state.
              </p>
            ) : null}
            <EventTimeline
              events={events.data}
              selectedId={selected}
              onSelect={select}
              label={`${label} evidence timeline`}
              clockBacking={d.clock_backing}
            />
          </>
        )}
      </section>
    </article>
  );
}
