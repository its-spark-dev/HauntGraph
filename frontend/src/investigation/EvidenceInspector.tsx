import { IdChip } from '../design';
import type { InspectableRecord } from './evidenceIndex';

export function EvidenceInspector({
  record,
  kindLabel,
  manifestId,
  onInspectManifest,
}: {
  record: InspectableRecord | null;
  kindLabel: string | null;
  manifestId: string | null;
  onInspectManifest: () => void;
}) {
  return (
    <div className="inv-inspector" data-testid="inspector">
      {manifestId ? (
        <button
          type="button"
          className="inv-button inv-button--quiet"
          onClick={onInspectManifest}
        >
          Inspect run manifest
        </button>
      ) : null}
      {record ? (
        <div
          role="region"
          aria-label="Selected stored record"
          aria-live="polite"
        >
          <p>
            <strong>{kindLabel}</strong>{' '}
            <IdChip value={record.id} label="Record id" />
          </p>
          <pre className="inv-pre" tabIndex={0} data-testid="inspector-json">
            {JSON.stringify(record.record, null, 2)}
          </pre>
        </div>
      ) : (
        <p className="inv-meta">
          Select a claim, observation, finding, verdict, graph node or timeline
          row to see the stored record exactly as the API returned it.
        </p>
      )}
    </div>
  );
}
