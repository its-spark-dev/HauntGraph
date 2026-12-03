import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useRunScenario } from '../api/hooks';
import { LabNotice, SpectralTrace } from '../design';
import { describeError } from '../api/describeError';
import { announce } from './announcer';
import { COMPARE_ROUTE_PREFIX } from './compareRoute';
import { BeforeAfterSummary } from './BeforeAfterSummary';
import { Difference } from './Difference';
import { ExecutionReport } from './ExecutionReport';
import { EmptyNotice, ErrorNotice } from './StatusViews';

function BackendStatus() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => api.health(signal),
    retry: false,
    refetchOnWindowFocus: false,
  });
  if (health.isError) {
    return (
      <ErrorNotice error={health.error} onRetry={() => void health.refetch()} />
    );
  }
  return (
    <p className="inv-meta" data-testid="backend-status" role="status">
      Backend:{' '}
      {health.isPending ? 'checking…' : health.data ? 'reachable' : 'unknown'}
    </p>
  );
}

/** Open a stored comparison by id. Navigates only; it never creates anything. */
function OpenStoredComparison() {
  const [text, setText] = useState('');
  const id = text.trim();
  return (
    <section aria-labelledby="open-h" className="inv-section">
      <h2 id="open-h">Open a stored comparison</h2>
      <form
        className="inv-compare-open"
        onSubmit={(e) => {
          e.preventDefault();
          if (id)
            window.location.hash = `${COMPARE_ROUTE_PREFIX}${encodeURIComponent(id)}`;
        }}
      >
        <label>
          Comparison id{' '}
          <input
            className="inv-input"
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="rtt_…"
            spellCheck={false}
            autoComplete="off"
            required
            data-testid="open-compare-id"
          />
        </label>
        <button
          type="submit"
          className="inv-button inv-button--quiet"
          data-testid="open-compare"
        >
          Open stored comparison
        </button>
      </form>
    </section>
  );
}

/** Proof-of-concept Investigation view (Task 10.2). */
export default function Investigation() {
  const [buggyId, setBuggyId] = useState<string | null>(null);
  const [correctedId, setCorrectedId] = useState<string | null>(null);
  // The stored comparison id, kept with the pair it belongs to. Remounting
  // the comparison section re-reads it by id and never creates another.
  const [comparison, setComparison] = useState<{
    before: string;
    after: string;
    id: string;
  } | null>(null);
  const buggy = useRunScenario();
  const corrected = useRunScenario();

  const run = (impl: 'buggy' | 'corrected') => {
    const m = impl === 'buggy' ? buggy : corrected;
    // The buttons use aria-disabled (not disabled) while a run is pending, so
    // keyboard focus stays on the button; a second press is ignored here.
    if (m.isPending) return;
    const set = impl === 'buggy' ? setBuggyId : setCorrectedId;
    const name = impl === 'buggy' ? 'Buggy' : 'Corrected';
    announce(`Running ${name} scenario.`);
    m.mutate(
      { impl, fault: 'on', seed: 1234 },
      {
        onSuccess: (ref) => {
          set(ref.execution_id);
          announce(`${name} scenario finished. Loading its evidence.`);
        },
        onError: (error) => {
          const d = describeError(error);
          announce(`${name} scenario failed. ${d.title}. ${d.detail}`);
        },
      },
    );
  };

  return (
    <main className="inv-shell">
      <header className="inv-hero">
        <h1 className="hg-wordmark" tabIndex={-1} aria-describedby="inv-lede">
          <SpectralTrace size={30} />
          HauntGraph
        </h1>
        <p className="inv-tagline">
          Every success leaves a trace. Some are ghosts.
        </p>
        <p className="inv-lede" id="inv-lede">
          An independent evidence observatory that detects when AI agents report
          success without achieving the required outcome.{' '}
          <span className="inv-lede__how">
            HauntGraph compares what an agent <em>reports</em> with what an
            independent check can <em>observe</em>. Run the buggy scenario to
            see a reported SUCCESS contradicted.
          </span>
        </p>
      </header>
      <LabNotice kind="laboratory-fixture">
        Every run here comes from the Fault_Lab&apos;s phantom_success scenario.
        It is fixture data, not a real-world observation.
      </LabNotice>
      <section aria-labelledby="run-h" className="inv-section inv-runbar">
        <h2 id="run-h">Run the scenario</h2>
        <div className="inv-actions">
          <button
            type="button"
            className={`inv-button${buggyId ? '' : ' inv-button--primary'}`}
            onClick={() => run('buggy')}
            aria-disabled={buggy.isPending}
            data-testid="run-buggy"
          >
            {buggy.isPending ? 'Running buggy scenario…' : 'Run Buggy scenario'}
          </button>
          <button
            type="button"
            className={`inv-button${buggyId && !correctedId ? ' inv-button--primary' : ''}`}
            onClick={() => run('corrected')}
            aria-disabled={corrected.isPending}
            data-testid="run-corrected"
          >
            {corrected.isPending
              ? 'Running corrected scenario…'
              : 'Run Corrected scenario'}
          </button>
        </div>
        <div className="inv-runmeta">
          <p className="inv-meta inv-hide-narrow">
            Fault injection on, seed 1234. The backend runs the implementation,
            then an independent checker reads the report database.
          </p>
          <BackendStatus />
        </div>
        {buggy.isError ? (
          <ErrorNotice error={buggy.error} onRetry={() => run('buggy')} />
        ) : null}
        {corrected.isError ? (
          <ErrorNotice
            error={corrected.error}
            onRetry={() => run('corrected')}
          />
        ) : null}
      </section>
      {buggyId && correctedId ? (
        <BeforeAfterSummary
          beforeId={buggyId}
          afterId={correctedId}
          fixRetestId={
            comparison &&
            comparison.before === buggyId &&
            comparison.after === correctedId
              ? comparison.id
              : null
          }
          onGoToComparison={() =>
            document.getElementById('diff-h')?.focus({ preventScroll: false })
          }
        />
      ) : null}
      {!buggyId && !correctedId ? (
        <EmptyNotice>
          No executions yet. Run the Buggy scenario to see what the agent
          reported next to what independent evidence shows.
        </EmptyNotice>
      ) : null}

      {buggyId ? <ExecutionReport executionId={buggyId} label="Buggy" /> : null}
      {correctedId ? (
        <ExecutionReport executionId={correctedId} label="Corrected" />
      ) : null}
      {buggyId && correctedId ? (
        <Difference
          buggyId={buggyId}
          correctedId={correctedId}
          fixRetestId={
            comparison &&
            comparison.before === buggyId &&
            comparison.after === correctedId
              ? comparison.id
              : null
          }
          onFixRetestCreated={(id) =>
            setComparison({ before: buggyId, after: correctedId, id })
          }
        />
      ) : null}
      <OpenStoredComparison />
      <footer className="inv-meta">
        <a className="app-link" href="#/design-system">
          Design system specimen
        </a>
      </footer>
    </main>
  );
}
