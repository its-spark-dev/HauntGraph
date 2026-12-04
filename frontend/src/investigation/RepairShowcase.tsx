import { useId } from 'react';
import { useManifest } from '../api/hooks';
import type { FixRetestComparison } from '../api/types';
import { GlyphSvg } from '../design';
import {
  DOCUMENTED_CASE,
  isDocumentedCase,
  showcaseEligible,
} from './showcase';
import './cinematic.css';

const short = (s: string | null | undefined) =>
  s ? (s.length > 12 ? s.slice(0, 7) : s) : null;

function Tag({ children }: { children: string }) {
  return (
    <span className="rsc__tag">
      <GlyphSvg
        decorative
        size={14}
        spec={{ shape: 'square', mark: 'undo', dashed: true }}
      />
      {children}
    </span>
  );
}

/**
 * Recorded Kiro repair showcase for a Git-verified stored comparison. It
 * renders nothing unless `showcaseEligible` holds. Steps 1 and 2 are a static
 * note from KIRO_USAGE.md and appear only for the documented case (matched by
 * the API's own before change_reference); nothing here is live editing.
 */
export function RepairShowcase({ r }: { r: FixRetestComparison }) {
  const headingId = useId();
  const bm = useManifest(r.before_execution_id);
  const am = useManifest(r.after_execution_id);
  if (!showcaseEligible(r)) return null;
  const beforeRef = bm.data?.change_reference ?? null;
  const afterRef = am.data?.change_reference ?? null;
  const documented = isDocumentedCase(beforeRef);
  const afterVerdict = r.after.current_verdict?.verdict ?? 'none';
  const afterAlignment = r.after.current_alignment?.alignment ?? 'none';
  const sourceDiffers =
    bm.data?.source_digest && am.data?.source_digest
      ? bm.data.source_digest !== am.data.source_digest
      : null;

  const afterDigest = am.data?.source_digest
    ? am.data.source_digest.slice(0, 8)
    : null;
  const noKiro = (
    <>
      <Tag>NOT IN STORED DATA</Tag> No Kiro activity is recorded in the stored
      data of this comparison.
    </>
  );
  return (
    <section
      className="rsc"
      aria-labelledby={headingId}
      data-testid="repair-showcase"
      data-documented-case={documented ? 'true' : 'false'}
    >
      <h2 id={headingId} className="rsc__title">
        The recorded repair, step by step
      </h2>
      <p className="rsc__sub" data-testid="showcase-subtitle">
        How the phantom was investigated and the source repaired.
      </p>
      <p className="inv-meta">
        <Tag>RECORDED</Tag> Opened from storage. Nothing on this page edits code
        or runs a session.
      </p>
      <ol className="rsc__steps">
        <li className="rsc__step" data-testid="showcase-step-investigate">
          <h3>1. Kiro investigated the evidence</h3>
          <p>
            {documented ? (
              <>
                <Tag>RECORDED, NOT LIVE</Tag> Kiro used HauntGraph&apos;s
                read-only MCP tools to read the verdict and evidence (recorded
                in KIRO_USAGE.md, Wave 17). No write-capable tool exists.
              </>
            ) : (
              noKiro
            )}
          </p>
        </li>
        <li className="rsc__step" data-testid="showcase-step-repair">
          <h3>2. Kiro repaired the source in its IDE</h3>
          <p>
            {documented ? (
              <>
                <Tag>RECORDED, NOT LIVE</Tag> The source edit happened in the
                Kiro IDE, not on this page (KIRO_USAGE.md, Wave 17).
              </>
            ) : (
              noKiro
            )}
          </p>
        </li>
        <li className="rsc__step" data-testid="showcase-step-git">
          <h3>3. Git confirms the source change</h3>
          <p>
            The server confirmed a Git change:{' '}
            <strong>{r.git_confirmed ? 'yes' : 'no'}</strong>.
          </p>
          <p data-testid="showcase-commits">
            Server-checked commits: before{' '}
            <code>{short(beforeRef) ?? 'not available'}</code> (original source,
            re-executed today), after{' '}
            <code>{short(afterRef) ?? 'not available'}</code> (the commit the
            repaired run was executed at). The server confirmed the ancestry,
            and that the repair file at each commit hashes to the stored source
            digest.
            {r.claimed_change_reference ? (
              <>
                {' '}
                (Claimed reference{' '}
                <code>{short(r.claimed_change_reference)}</code>.)
              </>
            ) : null}{' '}
            {sourceDiffers === null
              ? 'Source digests were not both returned.'
              : sourceDiffers
                ? 'The source digests differ.'
                : 'The source digests are identical.'}
          </p>
          {documented ? (
            <p className="inv-meta" data-testid="showcase-documented-note">
              Repository note, not API data: that file has not changed since the
              recorded Kiro repair commit{' '}
              <code>{DOCUMENTED_CASE.repairCommit}</code>
              {afterDigest ? (
                <>
                  {' '}
                  (same digest <code>{afterDigest}</code>)
                </>
              ) : null}
              .
            </p>
          ) : null}
          <details className="inv-details" data-testid="showcase-diff">
            <summary>Source diff</summary>
            <p className="inv-meta">
              The backend does not serve diffs, so none is shown and none is
              invented.
              {documented
                ? ` Inspect the change in the repository: commits ${DOCUMENTED_CASE.beforeCommit} and ${DOCUMENTED_CASE.repairCommit}.`
                : beforeRef && afterRef
                  ? ` Inspect the change between ${short(beforeRef)} and ${short(afterRef)} in the repository.`
                  : ''}
            </p>
          </details>
        </li>
        <li className="rsc__step" data-testid="showcase-step-reexecute">
          <h3>4. The repaired implementation was re-executed</h3>
          <p>
            <Tag>RECORDED</Tag> After run <code>{r.after_execution_id}</code>
            {r.after.implementation_version_label ? (
              <>
                {' '}
                (implementation{' '}
                <code>{r.after.implementation_version_label}</code>)
              </>
            ) : null}
            . Manifest equivalence with the before run:{' '}
            <strong data-testid="showcase-equivalence">
              {r.equivalence_ok ? 'equivalent' : 'not equivalent'}
            </strong>{' '}
            (task, contract, inputs, fault configuration and seed).
          </p>
        </li>
        <li className="rsc__step" data-testid="showcase-step-verify">
          <h3>5. The independent checker verified the result</h3>
          <p>
            Retest outcome <strong>{r.retest_outcome}</strong>. After run
            verdict <strong>{afterVerdict}</strong>, alignment{' '}
            <strong>{afterAlignment}</strong>, backed by{' '}
            {r.after.observation_ids.length} stored observation
            {r.after.observation_ids.length === 1 ? '' : 's'}.
          </p>
        </li>
      </ol>
      <p className="rsc__distinct" data-testid="showcase-distinction">
        Git confirmation (step 3) shows the source changed. It is not proof the
        behaviour is correct. The behavioural evidence is the retest verdict
        from the independent checker (step 5).
      </p>
    </section>
  );
}
