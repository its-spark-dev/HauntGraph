import { useEffect, useState } from 'react';
import { useFixRetest, useVerdict } from '../api/hooks';
import { ApiError } from '../api/client';
import { LabNotice, SpectralTrace } from '../design';
import { announce } from './announcer';
import { BeforeAfterSummary } from './BeforeAfterSummary';
import { Difference } from './Difference';
import { ExecutionReport } from './ExecutionReport';
import { ErrorNotice, LoadingNotice } from './StatusViews';
import { InvestigationProgress } from './InvestigationProgress';
import { deriveProgress } from './progress';
import { RepairShowcase } from './RepairShowcase';
import type { FixRetestComparison } from '../api/types';

/** Progress for a stored comparison: stages come from the stored records. */
function StoredProgress({
  r,
  exposed,
}: {
  r: FixRetestComparison;
  exposed: boolean;
}) {
  const verdict = useVerdict(r.before_execution_id);
  return (
    <InvestigationProgress
      source="stored"
      stages={deriveProgress({
        source: 'stored',
        caseOpened: true,
        beforeAlignment: verdict.data?.current_alignment?.alignment ?? null,
        exposed,
        comparison: r,
      })}
    />
  );
}

/**
 * Opens a stored before/after comparison by id (GET /fix-retest/{id}). It
 * only reads: no run is started and no comparison is created. Everything
 * shown is labeled RECORDED.
 */
export default function CompareStored({
  fixRetestId,
}: {
  fixRetestId: string;
}) {
  const stored = useFixRetest(fixRetestId);
  const notFound =
    stored.error instanceof ApiError && stored.error.status === 404;
  const loaded = stored.data !== undefined;
  // The reader engaged with the before run's evidence (a real interaction).
  const [exposed, setExposed] = useState(false);
  useEffect(() => {
    if (loaded) announce('Stored comparison loaded.');
    else if (notFound) announce('No stored comparison with this id.');
  }, [loaded, notFound]);
  return (
    <main className="inv-shell" data-testid="compare-stored">
      <header className="inv-hero">
        <h1 className="hg-wordmark" tabIndex={-1} aria-describedby="cmp-lede">
          <SpectralTrace size={30} />
          HauntGraph
        </h1>
        <p className="inv-tagline">
          Every success leaves a trace. Some are ghosts.
        </p>
        <p className="inv-lede" id="cmp-lede">
          A stored before and after comparison, opened by id.
        </p>
      </header>
      <LabNotice
        kind="recorded-replay"
        detail="This view only reads stored records. No scenario is run and no comparison is created."
      >
        Stored records only. Nothing is running.
      </LabNotice>
      <p className="inv-meta">
        <a className="app-link" href="#/">
          Back to the investigation
        </a>
      </p>
      {stored.isError ? (
        notFound ? (
          <div role="alert" className="inv-error" data-testid="compare-missing">
            <p className="inv-error__title">
              <span aria-hidden="true">⚠ </span>
              No stored comparison with this id
            </p>
            <p>
              Nothing is stored under <code>{fixRetestId}</code>.
            </p>
          </div>
        ) : (
          <ErrorNotice
            error={stored.error}
            onRetry={() => void stored.refetch()}
          />
        )
      ) : !stored.data ? (
        <LoadingNotice what="stored comparison" />
      ) : (
        <>
          <RepairShowcase r={stored.data} />
          <BeforeAfterSummary
            beforeId={stored.data.before_execution_id}
            afterId={stored.data.after_execution_id}
            names={['Before', 'After']}
            fixRetestId={fixRetestId}
            onGoToComparison={() =>
              document.getElementById('diff-h')?.focus({ preventScroll: false })
            }
          />
          <h2 id="expert-views" tabIndex={-1} className="inv-expert-h">
            Expert views
          </h2>
          <ExecutionReport
            executionId={stored.data.before_execution_id}
            label="Before"
            origin="recorded"
            onEngage={() => setExposed(true)}
            progressSlot={<StoredProgress r={stored.data} exposed={exposed} />}
          />
          <ExecutionReport
            executionId={stored.data.after_execution_id}
            label="After"
            origin="recorded"
          />
          <Difference
            buggyId={stored.data.before_execution_id}
            correctedId={stored.data.after_execution_id}
            fixRetestId={fixRetestId}
            origin="recorded"
            names={['Before', 'After']}
          />
        </>
      )}
    </main>
  );
}
