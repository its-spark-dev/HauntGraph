import type { KeyboardEvent, ReactNode, RefObject } from 'react';
import {
  asAlignment,
  asClassification,
  asObservationStatus,
  asObservationType,
  asToolOutcome,
  asVerdict,
} from '../api/guards';
import type {
  ClaimView,
  FindingView,
  GraphNode,
  ObservationView,
  ToolInvocationView,
} from '../api/types';
import {
  AlignmentBadge,
  EvidenceClassTag,
  IdChip,
  ProvenanceSeal,
  StateBadge,
  VerdictBadge,
} from '../design';
import {
  KIND_LABEL,
  KIND_TRUST_TEXT,
  type InspectableRecord,
} from './evidenceIndex';

/** Words for a provenance value the store may not hold. */
const recorded = (v: string | null) => v ?? 'not recorded';

/**
 * Provenance in words. Shows only what the API returns: producer, source of
 * truth, snapshot, condition binding and the verified flag. No verification
 * material is ever returned by the API, so none can appear here.
 */
function ProvenanceWords({ o }: { o: ObservationView }) {
  const p = o.provenance;
  return (
    <div className="inv-inspector__prov" data-testid="provenance-words">
      <ProvenanceSeal
        trust={p.verified ? 'verified' : 'unverified'}
        detail={p.verified ? 'verified: true' : 'verified: false'}
      />
      <p>
        {p.verified
          ? 'Provenance holds. The Evidence_Store re-checked this observation’s provenance when it served it, so it was produced by the named checker against the named source and snapshot.'
          : 'Provenance is not verified. Treat this observation as unproven.'}
      </p>
      <dl className="inv-dl">
        <dt>Producer</dt>
        <dd>{recorded(p.producer_id)}</dd>
        <dt>Source of truth</dt>
        <dd>
          {p.source_of_truth_id ? (
            <IdChip value={p.source_of_truth_id} label="Source of truth id" />
          ) : (
            'not recorded'
          )}
        </dd>
        <dt>Snapshot</dt>
        <dd>
          {p.snapshot_id ? (
            <IdChip value={p.snapshot_id} label="Snapshot id" />
          ) : (
            'not recorded'
          )}
        </dd>
        <dt>Condition binding</dt>
        <dd>
          {p.condition_binding ? (
            <IdChip value={p.condition_binding} label="Condition binding" />
          ) : (
            'not recorded'
          )}
        </dd>
        <dt>Verified</dt>
        <dd>{p.verified ? 'true' : 'false'}</dd>
      </dl>
    </div>
  );
}

/** One observation with its Evidence_Classification label beside it. */
function ObservationDetail({
  o,
  onSelect,
  current,
}: {
  o: ObservationView;
  onSelect?: (id: string) => void;
  current?: boolean;
}) {
  const type = asObservationType(o.observation_type);
  const status = asObservationStatus(o.status);
  const cls = asClassification(o.classification);
  return (
    <li
      className="inv-card"
      data-testid="inspector-observation"
      data-record-id={o.id}
      aria-current={current ? 'true' : undefined}
    >
      <div className="inv-card__row" data-testid="inspector-evidence-head">
        <strong>{o.source}</strong>
        {cls ? (
          <EvidenceClassTag classification={cls} />
        ) : (
          <span>unrecognized classification: {o.classification}</span>
        )}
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
      </div>
      <dl className="inv-dl">
        <dt>Observation</dt>
        <dd>
          <IdChip value={o.id} label="Observation id" />
        </dd>
        <dt>Observation type</dt>
        <dd>{o.observation_type}</dd>
        <dt>Captured (capture_ts)</dt>
        <dd>
          <time dateTime={o.capture_ts}>{o.capture_ts}</time>{' '}
          {o.timestamp_trusted
            ? '(trusted timestamp)'
            : '(untrusted timestamp: not used to decide the verdict)'}
        </dd>
        <dt>Ingestion sequence</dt>
        <dd>{o.ingestion_seq}</dd>
        <dt>Status</dt>
        <dd>
          {o.status === 'active'
            ? 'active'
            : `${o.status}: kept as evidence, not active`}
        </dd>
      </dl>
      <ProvenanceWords o={o} />
      {onSelect ? (
        <button
          type="button"
          className="inv-button inv-button--quiet"
          aria-pressed={current === true}
          onClick={() => onSelect(o.id)}
        >
          Inspect observation {o.id.slice(-6)}
        </button>
      ) : null}
    </li>
  );
}

function ConditionDetail({
  id,
  record,
  onSelect,
}: {
  id: string;
  record: InspectableRecord | undefined;
  onSelect: (id: string) => void;
}) {
  if (!record) {
    return (
      <p data-testid="inspector-missing-ref" role="status">
        Contract condition <code>{id}</code> is referenced but was not found in
        the stored graph. Nothing is shown in its place.
      </p>
    );
  }
  const node = record.record as GraphNode;
  const d = node.data;
  return (
    <div
      className="inv-card"
      data-testid="inspector-condition"
      data-record-id={id}
    >
      <div className="inv-card__row">
        <strong>Contract condition</strong>
        <span className="inv-meta">
          Declared before evaluation. Not evidence, so it carries no evidence
          classification.
        </span>
      </div>
      <dl className="inv-dl">
        <dt>Condition</dt>
        <dd>
          <IdChip value={id} label="Condition id" />
        </dd>
        <dt>Observable source</dt>
        <dd>{String(d.observable_source ?? 'not recorded')}</dd>
        <dt>Predicate</dt>
        <dd>{String(d.predicate_operator ?? 'not recorded')}</dd>
        <dt>Observation window</dt>
        <dd>
          {d.observation_window_ms === undefined
            ? 'not recorded'
            : `${String(d.observation_window_ms)} ms`}
        </dd>
        <dt>Required</dt>
        <dd>
          {d.required === undefined ? 'not recorded' : String(d.required)}
        </dd>
      </dl>
      <button
        type="button"
        className="inv-button inv-button--quiet"
        onClick={() => onSelect(id)}
      >
        Inspect contract condition {id.slice(-6)}
      </button>
    </div>
  );
}

function FindingDetail({
  f,
  index,
  onSelect,
}: {
  f: FindingView;
  index: ReadonlyMap<string, InspectableRecord>;
  onSelect: (id: string) => void;
}) {
  const cls = asClassification(f.classification);
  return (
    <>
      <div className="inv-card__row" data-testid="inspector-evidence-head">
        <strong>{f.kind.replace(/_/g, ' ')}</strong>
        {cls ? (
          <EvidenceClassTag classification={cls} />
        ) : (
          <span>unrecognized classification: {f.classification}</span>
        )}
      </div>
      <p>{f.note}</p>
      <section aria-label="Referenced contract condition">
        <h4 className="inv-subhead">Contract condition referenced</h4>
        {f.condition_id ? (
          <ConditionDetail
            id={f.condition_id}
            record={index.get(f.condition_id)}
            onSelect={onSelect}
          />
        ) : (
          <p>This finding references no contract condition.</p>
        )}
      </section>
      <section aria-label="Referenced observations">
        <h4 className="inv-subhead">
          Observations referenced ({f.observation_ids.length})
        </h4>
        {f.observation_ids.length === 0 ? (
          <p data-testid="inspector-no-observations">
            This finding references zero observations. It records an evidence
            gap; no observation is invented to fill it.
          </p>
        ) : (
          <ul className="inv-cards" aria-label="Referenced observations">
            {f.observation_ids.map((id) => {
              const r = index.get(id);
              return r && r.kind === 'observation' ? (
                <ObservationDetail
                  key={id}
                  o={r.record as ObservationView}
                  onSelect={onSelect}
                />
              ) : (
                <li
                  key={id}
                  className="inv-card"
                  data-testid="inspector-missing-ref"
                >
                  Observation <code>{id}</code> is referenced by this finding
                  but was not found in the stored evidence. Nothing is shown in
                  its place.
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}

function Row({ k, children }: { k: string; children: ReactNode }) {
  return (
    <>
      <dt>{k}</dt>
      <dd>{children}</dd>
    </>
  );
}

function recordBody(
  record: InspectableRecord,
  index: ReadonlyMap<string, InspectableRecord>,
  onSelect: (id: string) => void,
): ReactNode {
  switch (record.kind) {
    case 'finding':
      return (
        <FindingDetail
          f={record.record as FindingView}
          index={index}
          onSelect={onSelect}
        />
      );
    case 'observation': {
      const o = record.record as ObservationView;
      const citing = [...index.values()].filter(
        (r) =>
          r.kind === 'finding' &&
          (r.record as FindingView).observation_ids.includes(o.id),
      );
      return (
        <>
          <ul className="inv-cards" aria-label="Selected observation">
            <ObservationDetail o={o} current />
          </ul>
          <p className="inv-meta" data-testid="inspector-cited-by">
            {citing.length === 0
              ? 'No stored finding cites this observation.'
              : 'Cited by finding:'}{' '}
            {citing.map((r) => (
              <button
                key={r.id}
                type="button"
                className="inv-button inv-button--quiet"
                onClick={() => onSelect(r.id)}
              >
                Inspect finding {r.id.slice(-6)}
              </button>
            ))}
          </p>
        </>
      );
    }
    case 'claim': {
      const c = record.record as ClaimView;
      return (
        <>
          <ProvenanceSeal trust="unverified" detail="untrusted self-report" />
          <dl className="inv-dl">
            <Row k="Reported status">{c.reported_status}</Row>
            <Row k="Captured (capture_ts)">
              <time dateTime={c.capture_ts}>{c.capture_ts}</time>
            </Row>
            <Row k="Ingestion sequence">{c.ingestion_seq}</Row>
          </dl>
          <p>
            This is what the agent said about itself. It never decides the
            verdict and is not an observation.
          </p>
        </>
      );
    }
    case 'tool_invocation': {
      const t = record.record as ToolInvocationView;
      const outcome = asToolOutcome(t.outcome);
      return (
        <dl className="inv-dl">
          <Row k="Tool">
            <code>{t.tool_name}</code>
          </Row>
          <Row k="Attempt">{t.attempt_number}</Row>
          <Row k="Outcome">
            {outcome ? (
              <StateBadge
                state={{ domain: 'toolOutcome', value: outcome }}
                size="sm"
              />
            ) : (
              t.outcome
            )}
          </Row>
          <Row k="Captured (capture_ts)">
            <time dateTime={t.capture_ts}>{t.capture_ts}</time>
          </Row>
          <Row k="Ingestion sequence">{t.ingestion_seq}</Row>
        </dl>
      );
    }
    case 'verdict': {
      const v = record.record as {
        verdict: string;
        evaluation_time: string;
        seq_cutoff: number;
        is_current?: boolean;
      };
      const verdict = asVerdict(v.verdict);
      return (
        <dl className="inv-dl">
          <Row k="Verdict">
            {verdict ? <VerdictBadge verdict={verdict} size="sm" /> : v.verdict}
          </Row>
          <Row k="Evaluated (evaluation_time)">
            <time dateTime={v.evaluation_time}>{v.evaluation_time}</time>{' '}
            (logical time of the evaluation, not a captured fact)
          </Row>
          <Row k="Evidence cutoff (seq_cutoff)">{v.seq_cutoff}</Row>
          <Row k="Status">
            {v.is_current === false
              ? 'Historical: superseded by a later evaluation, kept as what was concluded then'
              : 'Current verdict'}
          </Row>
        </dl>
      );
    }
    case 'alignment': {
      const a = record.record as {
        alignment: string;
        recorded_at: string;
        is_current?: boolean;
      };
      const alignment = asAlignment(a.alignment);
      return (
        <dl className="inv-dl">
          <Row k="Alignment">
            {alignment ? (
              <AlignmentBadge alignment={alignment} size="sm" />
            ) : (
              a.alignment
            )}
          </Row>
          <Row k="Recorded (recorded_at)">
            <time dateTime={a.recorded_at}>{a.recorded_at}</time> (when the
            derived record was written, not a captured fact)
          </Row>
          <Row k="Status">
            {a.is_current === false
              ? 'Historical: superseded by a later alignment'
              : 'Current alignment'}
          </Row>
        </dl>
      );
    }
    default:
      return null;
  }
}

/**
 * The evidence inspector (R7.7, R7.9). It is a named region that receives
 * focus when something is selected; Escape or the Back button returns focus
 * to the control that made the selection.
 */
export function EvidenceInspector({
  label,
  selectedId,
  record,
  index,
  manifestId,
  onSelect,
  onInspectManifest,
  canReturn,
  onReturn,
  panelRef,
}: {
  label: string;
  selectedId: string | null;
  record: InspectableRecord | null;
  index: ReadonlyMap<string, InspectableRecord>;
  manifestId: string | null;
  onSelect: (id: string) => void;
  onInspectManifest: () => void;
  canReturn: boolean;
  onReturn: () => void;
  panelRef: RefObject<HTMLDivElement>;
}) {
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape' && canReturn) {
      e.preventDefault();
      onReturn();
    }
  };
  return (
    <div
      className="inv-inspector"
      data-testid="inspector"
      role="region"
      aria-label={`${label} evidence inspector`}
      tabIndex={-1}
      ref={panelRef}
      onKeyDown={onKeyDown}
    >
      <div className="inv-card__row">
        {manifestId ? (
          <button
            type="button"
            className="inv-button inv-button--quiet"
            onClick={onInspectManifest}
          >
            Inspect run manifest
          </button>
        ) : null}
        {canReturn ? (
          <button
            type="button"
            className="inv-button inv-button--quiet"
            data-testid="inspector-return"
            onClick={onReturn}
          >
            Back to where I selected this (Esc)
          </button>
        ) : null}
      </div>
      {selectedId && !record ? (
        <p role="status" data-testid="inspector-missing">
          No stored record with id <code>{selectedId}</code> was found in this
          execution&apos;s evidence. Nothing is shown in its place.
        </p>
      ) : record ? (
        <div
          role="group"
          aria-label="Selected stored record"
          aria-live="polite"
          data-record-id={record.id}
          data-testid="inspector-record"
        >
          <p>
            <strong>{KIND_LABEL[record.kind]}</strong>{' '}
            <IdChip value={record.id} label="Record id" />
          </p>
          <p className="inv-meta" data-testid="inspector-trust">
            {KIND_TRUST_TEXT[record.kind]}
          </p>
          {recordBody(record, index, onSelect)}
          <p className="inv-subhead">
            Stored record exactly as the API returned it
          </p>
          <pre className="inv-pre" tabIndex={0} data-testid="inspector-json">
            {JSON.stringify(record.record, null, 2)}
          </pre>
        </div>
      ) : (
        <p className="inv-meta">
          Select a claim, observation, finding, verdict, graph node or timeline
          row to see the stored record and what it references.
        </p>
      )}
    </div>
  );
}
