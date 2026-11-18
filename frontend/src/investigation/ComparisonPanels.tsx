import { asVerdict } from '../api/guards';
import type { ClaimView, VerdictView } from '../api/types';
import { ClaimOutcomePanels, IdChip } from '../design';
import { EmptyNotice } from './StatusViews';

/** Explicit, text-only wording of a reported status; unknown values are shown verbatim. */
function reportedText(status: string): string {
  return status.replace(/_/g, ' ').toUpperCase();
}

/**
 * The agent's reported claim and the independently computed verdict, in two
 * labeled panels. Both read stored records only. A PENDING verdict (the
 * observation window is still open) is stated as pending: it is neither
 * passed nor failed, and is never given the VERIFIED or VIOLATION wording.
 */
export function ComparisonPanels({
  label,
  claim,
  verdict,
  onInspect,
}: {
  label: string;
  claim: ClaimView | undefined;
  verdict: VerdictView;
  onInspect: (id: string) => void;
}) {
  const current = verdict.current_verdict;
  const verdictValue = asVerdict(current?.verdict);
  const perCondition = Object.entries(current?.per_condition ?? {});
  return (
    <ClaimOutcomePanels
      headingLevel={3}
      reported={{
        title: `${label}: agent reported`,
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
              onClick={() => onInspect(claim.id)}
            >
              Inspect claim {claim.id.slice(-6)}
            </button>
          </>
        ) : (
          <EmptyNotice>No claim was recorded.</EmptyNotice>
        ),
      }}
      verified={{
        title: `${label}: independently verified`,
        verdict: verdictValue ?? undefined,
        children: current ? (
          <>
            <p className="inv-big" data-testid="current-verdict">
              {current.verdict}
            </p>
            {verdictValue === 'PENDING' ? (
              <p data-testid="pending-notice">
                Pending: the observation window is still open, so there is no
                final outcome. This is not a pass and not a failure.
              </p>
            ) : null}
            {perCondition.length > 0 ? (
              <ul className="inv-list" data-testid="per-condition">
                {perCondition.map(([conditionId, result]) => (
                  <li key={conditionId}>
                    <IdChip value={conditionId} label="Condition id" />{' '}
                    <strong>{result}</strong>
                  </li>
                ))}
              </ul>
            ) : null}
            <p className="inv-meta">
              Current verdict record{' '}
              <IdChip value={current.id} label="Verdict record id" />
            </p>
            <button
              type="button"
              className="inv-button inv-button--quiet"
              onClick={() => onInspect(current.id)}
            >
              Inspect verdict {current.id.slice(-6)}
            </button>
          </>
        ) : (
          <EmptyNotice>No verdict has been evaluated yet.</EmptyNotice>
        ),
      }}
    />
  );
}
