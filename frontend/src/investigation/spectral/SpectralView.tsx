import { useId, type CSSProperties } from 'react';
import {
  asAlignment,
  asClassification,
  asObservationStatus,
  asObservationType,
  asToolOutcome,
  asVerdict,
} from '../../api/guards';
import type {
  FindingView,
  GraphView,
  ObservationView,
  ToolInvocationView,
} from '../../api/types';
import {
  AlignmentBadge,
  EvidenceClassTag,
  ForensicLens,
  GhostOutline,
  GlyphSvg,
  IdChip,
  PANEL_LABELS,
  StateBadge,
  VerdictBadge,
  VerifiedSeal,
  alignmentPresentation,
  effectClass,
  stateColorStyle,
} from '../../design';
import type { ClaimAlignment } from '../../domain/types';
import { KIND_LABEL, type InspectableKind } from '../evidenceIndex';
import { Disclosure } from '../Disclosure';
import { EmptyNotice } from '../StatusViews';
import {
  reportedText,
  type BackingRecord,
  type BackingRole,
  type ConditionRow,
  type HistoryRow,
  type SpectralModel,
} from './deriveSpectral';
import { RevealReality } from './RevealReality';
import './spectral.css';

const ROLE_TEXT: Record<BackingRole, string> = {
  contradicts: 'Contradicts the claim',
  'shows-more': 'Shows more was achieved than claimed',
  agrees: 'Agrees with the claim',
  unresolved: 'Not decisive yet',
  'agent-side': 'Agent-side (not proof)',
  derived: 'Derived by the engine',
};

/** Headline and detail per presentation. Wording is fixed by R7.3 to R7.5. */
function headline(m: SpectralModel): { title: string; detail: string } {
  switch (m.alignment) {
    case 'OVERCLAIM':
      return {
        title: 'Evidence-backed mismatch: OVERCLAIM',
        detail: '',
      };
    case 'UNDERCLAIM':
      return {
        title: 'Evidence-backed mismatch: UNDERCLAIM',
        detail: `More was achieved than the agent reported.`,
      };
    case 'MATCH':
      return {
        title: 'No verified mismatch',
        detail: `Claim and verdict agree. Nothing is highlighted as a contradiction.`,
      };
    default:
      return {
        title: 'Insufficient or pending verification',
        detail: `${m.notAssessableReason ?? ''} This is neither a confirmed match nor a contradiction.`,
      };
  }
}

function InspectButton({
  id,
  kind,
  onInspect,
  selected,
}: {
  id: string;
  kind: InspectableKind;
  onInspect: (id: string) => void;
  selected: boolean;
}) {
  return (
    <button
      type="button"
      className="inv-button inv-button--quiet"
      aria-pressed={selected}
      onClick={() => onInspect(id)}
    >
      Inspect {KIND_LABEL[kind].toLowerCase()} {id.slice(-6)}
    </button>
  );
}

function RecordSummary({ b }: { b: BackingRecord }) {
  switch (b.kind) {
    case 'claim': {
      const status = (b.record as { reported_status: string }).reported_status;
      return (
        <span>
          Reported <strong>{reportedText(status)}</strong>
        </span>
      );
    }
    case 'tool_invocation': {
      const t = b.record as ToolInvocationView;
      const outcome = asToolOutcome(t.outcome);
      return (
        <span className="spx__inline">
          <code>{t.tool_name}</code> attempt {t.attempt_number}
          {outcome ? (
            <StateBadge
              state={{ domain: 'toolOutcome', value: outcome }}
              size="sm"
            />
          ) : (
            <strong>{t.outcome}</strong>
          )}
        </span>
      );
    }
    case 'observation': {
      const o = b.record as ObservationView;
      const type = asObservationType(o.observation_type);
      const status = asObservationStatus(o.status);
      const cls = asClassification(o.classification);
      return (
        <span className="spx__inline">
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
        </span>
      );
    }
    case 'finding': {
      const f = b.record as FindingView;
      const cls = asClassification(f.classification);
      return (
        <span className="spx__inline">
          {f.note}
          {cls ? <EvidenceClassTag classification={cls} /> : null}
        </span>
      );
    }
    case 'verdict': {
      const v = asVerdict((b.record as { verdict: string }).verdict);
      return v ? <VerdictBadge verdict={v} size="sm" /> : null;
    }
    case 'alignment': {
      const a = asAlignment((b.record as { alignment: string }).alignment);
      return a ? <AlignmentBadge alignment={a} size="sm" /> : null;
    }
  }
}

function BackingList({
  title,
  items,
  onInspect,
  selectedId,
  highlight,
}: {
  title: string;
  items: BackingRecord[];
  onInspect: (id: string) => void;
  selectedId: string | null;
  highlight: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <div className="spx__group">
      <h5 className="spx__grouptitle">{title}</h5>
      <ul className="spx__records" aria-label={title}>
        {items.map((b) => (
          <li
            key={b.id}
            className={`spx__record${highlight && b.role === 'contradicts' ? ' spx__record--hl' : ''}`}
            data-testid="spectral-record"
            data-record-id={b.id}
            aria-current={selectedId === b.id ? 'true' : undefined}
            data-record-kind={b.kind}
            data-spectral-role={b.role}
            data-current={
              b.isCurrent === undefined ? undefined : String(b.isCurrent)
            }
          >
            <span className="spx__role">
              {highlight && b.role !== 'agent-side' && b.role !== 'derived' ? (
                <GlyphSvg
                  spec={{ shape: 'octagon', mark: 'crosshair', filled: true }}
                  size={14}
                  decorative
                />
              ) : null}{' '}
              {KIND_LABEL[b.kind]} · {ROLE_TEXT[b.role]}
              {b.isCurrent ? ' · current' : ''}
            </span>
            <RecordSummary b={b} />
            <span className="spx__because">{b.because}</span>
            <span className="spx__inline">
              <IdChip value={b.id} label={`${KIND_LABEL[b.kind]} id`} />
              <InspectButton
                id={b.id}
                kind={b.kind}
                onInspect={onInspect}
                selected={selectedId === b.id}
              />
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ConditionRows({
  rows,
  highlight,
  inspectable,
  onInspect,
  selectedId,
}: {
  rows: ConditionRow[];
  highlight: boolean;
  inspectable: (id: string) => boolean;
  onInspect: (id: string) => void;
  selectedId: string | null;
}) {
  if (rows.length === 0) return null;
  return (
    <ul className="spx__conds" aria-label="Contract conditions">
      {rows.map((c) => {
        const hl = highlight && c.backsMismatch;
        const result = asVerdict(c.result);
        return (
          <li
            key={c.id}
            className={`spx__cond${hl ? ' spx__cond--hl hg-fx-highlight' : ''}`}
            data-testid={
              c.result !== 'SATISFIED' ? 'unmet-condition' : 'met-condition'
            }
            data-record-id={c.id}
            aria-current={selectedId === c.id ? 'true' : undefined}
            data-spectral={hl ? 'highlight' : undefined}
          >
            <span className="spx__inline">
              {hl ? (
                <GlyphSvg
                  spec={{ shape: 'octagon', mark: 'cross', filled: true }}
                  size={16}
                  decorative
                />
              ) : null}
              <IdChip value={c.id} label="Condition id" />
              <strong>{c.result}</strong>
              {result ? <VerdictBadge verdict={result} size="sm" /> : null}
            </span>
            {hl ? (
              <span className="spx__because">
                Mismatch condition: the claim cannot be reconciled with this
                stored result.
              </span>
            ) : null}
            {inspectable(c.id) ? (
              <InspectButton
                id={c.id}
                kind="contract_condition"
                onInspect={onInspect}
                selected={selectedId === c.id}
              />
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function History({
  title,
  rows,
  currentId,
}: {
  title: string;
  rows: HistoryRow[];
  currentId: string | null;
}) {
  const historical = rows.filter((r) => !r.isCurrent);
  return (
    <div className="spx__group">
      <h5 className="spx__grouptitle">{title}</h5>
      <p className="inv-meta">
        Current record: {currentId ? <IdChip value={currentId} /> : 'none'}.{' '}
        {historical.length === 0
          ? 'No earlier records.'
          : `${historical.length} earlier record${historical.length === 1 ? '' : 's'} are historical and do not drive this view:`}
      </p>
      {historical.length > 0 ? (
        <ul className="spx__records" aria-label={`${title}, historical`}>
          {historical.map((r) => (
            <li
              key={r.id}
              className="spx__record spx__record--historical"
              data-testid="spectral-historical"
              data-record-id={r.id}
              data-current="false"
            >
              <span className="spx__role">Historical (superseded)</span>
              <span>{r.value}</span>
              <IdChip value={r.id} />
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** Stage glyph bigger than a badge, drawn from the alignment presentation. */
function StageGlyph({ alignment }: { alignment: ClaimAlignment }) {
  return (
    <GlyphSvg
      spec={alignmentPresentation[alignment].glyph}
      size={40}
      decorative
    />
  );
}

/**
 * The Spectral_View (R7.3 to R7.6). The claim ("Reported_State") is drawn as a
 * ghost layer over the independently observed reality, and the presentation
 * (mismatch / no mismatch / not assessable) differs by SHAPE, BORDER PATTERN
 * and TEXT; colour only reinforces it. Every listed record carries its stable
 * id and an Inspect button; nothing here is a drawing without a stored record.
 */
export function SpectralView({
  model,
  graph,
  active,
  onActiveChange,
  selectedId,
  onInspect,
  isInspectable,
  runLabel,
  onRevealed,
}: {
  model: SpectralModel;
  graph?: GraphView;
  active: boolean;
  onActiveChange: (active: boolean) => void;
  selectedId: string | null;
  onInspect: (id: string) => void;
  isInspectable: (id: string) => boolean;
  /** Names the run (e.g. Buggy), so two views on one page have distinct region names. */
  runLabel?: string;
  /** The reader started Reveal Reality. */
  onRevealed?: () => void;
}) {
  const headingId = useId();
  const regionName = runLabel
    ? `Spectral_View, ${runLabel} run`
    : 'Spectral_View';
  const nodeById = new Map((graph?.nodes ?? []).map((n) => [n.id, n]));
  const labelOf = (id: string) => {
    const n = nodeById.get(id);
    return n ? `${KIND_LABEL[n.kind]} ${n.label}` : id;
  };
  const { alignment, presentation } = model;
  if (!alignment || presentation === 'none') {
    return (
      <section
        className="spx"
        data-testid="spectral-reveal"
        data-alignment="none"
        data-presentation="none"
        aria-label={regionName}
      >
        <h3 id={headingId}>Spectral_View</h3>
        <EmptyNotice>
          No alignment has been recorded for this execution yet. Nothing is
          inferred.
        </EmptyNotice>
      </section>
    );
  }
  const text = headline(model);
  const mismatch = presentation === 'mismatch';
  const style = stateColorStyle({
    domain: 'alignment',
    value: alignment,
  }) as CSSProperties;
  const ghostEffect = effectClass(
    alignment === 'OVERCLAIM' || alignment === 'UNDERCLAIM'
      ? 'phantomOverlay'
      : alignment === 'NOT_ASSESSABLE'
        ? 'fog'
        : null,
  );
  const group = (roles: BackingRole[]) =>
    model.backing.filter((b) => roles.includes(b.role));
  const observationCount = model.backing.filter(
    (b) => b.kind === 'observation',
  ).length;
  return (
    <section
      className="spx"
      data-testid="spectral-reveal"
      data-alignment={alignment}
      data-presentation={presentation}
      data-active={active ? 'true' : 'false'}
      aria-label={regionName}
      style={style}
    >
      <span className="spx__scan" aria-hidden="true" />
      <header className="spx__head">
        <h3 id={headingId} className="spx__title">
          <ForensicLens size={22} />
          Spectral_View
        </h3>
        <p className="spx__lead">
          <AlignmentBadge alignment={alignment} size="lg" />{' '}
          <span data-testid="alignment-text">{alignment}</span>
          <span className="inv-meta">
            {' '}
            {active ? 'lens revealed' : 'lens hidden'}
          </span>
        </p>
        <button
          type="button"
          className="inv-button spx__toggle"
          aria-pressed={active}
          data-testid="spectral-toggle"
          onClick={() => onActiveChange(!active)}
        >
          Reveal Spectral_View
        </button>
      </header>
      {!active ? (
        <p className="inv-meta" data-testid="spectral-hidden">
          The lens is hidden. Reveal it to lay the agent&apos;s claim over the
          independent evidence and list the stored records behind the result.
        </p>
      ) : (
        <div className="spx__lens" data-testid="spectral-lens">
          <div
            className={`spx__banner spx__banner--${presentation}${mismatch ? ' hg-fx-highlight' : ''}`}
            data-testid="spectral-banner"
          >
            <StageGlyph alignment={alignment} />
            <div>
              <h4 className="spx__headline" data-testid="spectral-headline">
                {text.title}
              </h4>
              {text.detail ? (
                <p data-testid="spectral-detail">{text.detail}</p>
              ) : null}
            </div>
          </div>

          <RevealReality
            model={model}
            onInspect={onInspect}
            selectedId={selectedId}
            onRevealed={onRevealed}
          />
          <div className={`spx__stage spx__stage--${presentation}`}>
            <div
              className={`spx__layer spx__layer--claim ${ghostEffect}`}
              data-testid="spectral-claim-layer"
            >
              <div className="spx__layerhead">
                <p className="spx__layerlabel">
                  {PANEL_LABELS['reported-claim']}
                </p>
                <p className="spx__layername">
                  <GhostOutline size={16} />
                  Ghost layer: the agent's claim
                </p>
              </div>
              <p className="spx__caption">What the agent claims happened.</p>
              {model.claim ? (
                <>
                  <p className="spx__big" data-testid="spectral-claimed">
                    Claimed {reportedText(model.claim.reported_status)}
                  </p>
                  <span className="spx__inline">
                    <IdChip value={model.claim.id} label="Claim id" />
                    <InspectButton
                      id={model.claim.id}
                      kind="claim"
                      onInspect={onInspect}
                      selected={selectedId === model.claim.id}
                    />
                  </span>
                </>
              ) : (
                <EmptyNotice>No claim was recorded.</EmptyNotice>
              )}
            </div>
            <div
              className="spx__layer spx__layer--reality"
              data-testid="spectral-reality-layer"
            >
              <div className="spx__layerhead">
                <div className="spx__layerhead">
                  <p className="spx__layerlabel">
                    {PANEL_LABELS['verified-outcome']}
                  </p>
                  <p className="spx__layername">
                    <VerifiedSeal size={16} />
                    Independent witness
                  </p>
                </div>
              </div>
              <p className="spx__caption">
                What the evidence actually reveals.
              </p>
              <p className="spx__big">
                {model.verdict ? (
                  <VerdictBadge verdict={model.verdict} />
                ) : null}{' '}
                <span data-testid="spectral-verdict">{model.verdict}</span>
              </p>
              <ConditionRows
                rows={model.conditions}
                highlight={mismatch}
                inspectable={isInspectable}
                onInspect={onInspect}
                selectedId={selectedId}
              />
            </div>
          </div>

          <div className="spx__backing" data-testid="spectral-backing">
            <Disclosure
              testId="spectral-more"
              summary={`${
                mismatch
                  ? 'Records backing this mismatch'
                  : presentation === 'no-mismatch'
                    ? 'Records the claim and outcome agree on'
                    : 'Stored records, none of them decisive'
              }: ${observationCount} observations, ${model.backing.length - observationCount} other records, ${model.relations.length} relationships`}
            >
              <BackingList
                title="Independent observations"
                items={group([
                  'contradicts',
                  'shows-more',
                  'agrees',
                  'unresolved',
                ])}
                onInspect={onInspect}
                selectedId={selectedId}
                highlight={mismatch}
              />
              <BackingList
                title="Findings"
                items={model.backing.filter((b) => b.kind === 'finding')}
                onInspect={onInspect}
                selectedId={selectedId}
                highlight={false}
              />
              <BackingList
                title="Agent-side claim and tool attempts"
                items={group(['agent-side'])}
                onInspect={onInspect}
                selectedId={selectedId}
                highlight={false}
              />
              <BackingList
                title="Current verdict and alignment records"
                items={model.backing.filter(
                  (b) => b.kind === 'verdict' || b.kind === 'alignment',
                )}
                onInspect={onInspect}
                selectedId={selectedId}
                highlight={false}
              />
              <div className="spx__group">
                <h5 className="spx__grouptitle">Stored graph relationships</h5>
                {!graph ? (
                  <p className="inv-meta">
                    The evidence graph is still loading.
                  </p>
                ) : model.relations.length === 0 ? (
                  <p className="inv-meta">
                    The graph holds no stored edge between these records.
                  </p>
                ) : (
                  <ul
                    className="spx__records spx__relations"
                    aria-label="Spectral_View relationships"
                    data-testid="spectral-relations"
                  >
                    {model.relations.map((e) => (
                      <li
                        key={e.id}
                        className="spx__record"
                        data-testid="spectral-relation"
                        data-edge-id={e.id}
                      >
                        {labelOf(e.source)} <strong>{e.relation}</strong>{' '}
                        {labelOf(e.target)}{' '}
                        <span className="inv-meta">({e.basis_detail})</span>
                      </li>
                    ))}
                  </ul>
                )}
                {mismatch ? (
                  <p className="inv-meta">
                    The same nodes and edges are outlined, and marked in text,
                    in the evidence graph below.
                  </p>
                ) : null}
              </div>
              <History
                title="Verdict record history"
                rows={model.verdictHistory}
                currentId={model.verdictRecordId}
              />
              <History
                title="Alignment record history"
                rows={model.alignmentHistory}
                currentId={model.alignmentRecordId}
              />
            </Disclosure>
            {selectedId ? (
              <p
                className="inv-meta"
                role="status"
                data-testid="spectral-selected"
              >
                Inspecting record <code>{selectedId}</code>. Its stored content
                is in the Evidence inspector below.
              </p>
            ) : null}
          </div>
        </div>
      )}
    </section>
  );
}
