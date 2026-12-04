import { fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import App from '../App';
import {
  CLAIM_ALIGNMENT_VALUES,
  EVIDENCE_CLASSIFICATION_VALUES,
  VERDICT_VALUES,
} from '../domain/types';
import {
  AlignmentBadge,
  ClaimOutcomePanels,
  EvidenceClassTag,
  IdChip,
  LabNotice,
  ProvenanceSeal,
  ReactFlowNodeFrame,
  StateGlyph,
  TimelineRow,
  VerdictBadge,
  alignmentPresentation,
  classificationPresentation,
  truncateId,
  verdictPresentation,
} from './index';
import DesignSpecimen from './DesignSpecimen';

describe('badges', () => {
  it.each(VERDICT_VALUES)(
    'VerdictBadge %s shows label and accessible name',
    (v) => {
      render(<VerdictBadge verdict={v} />);
      const label = verdictPresentation[v].label;
      expect(screen.getByText(label)).toBeVisible();
      expect(
        screen.getByRole('img', { name: `Verdict: ${label}` }),
      ).toBeInTheDocument();
    },
  );

  it.each(CLAIM_ALIGNMENT_VALUES)(
    'AlignmentBadge %s shows label and accessible name',
    (a) => {
      render(<AlignmentBadge alignment={a} />);
      const label = alignmentPresentation[a].label;
      expect(screen.getByText(label)).toBeVisible();
      expect(
        screen.getByRole('img', { name: `Claim alignment: ${label}` }),
      ).toBeInTheDocument();
    },
  );

  it.each(EVIDENCE_CLASSIFICATION_VALUES)('EvidenceClassTag %s', (c) => {
    render(<EvidenceClassTag classification={c} />);
    const label = classificationPresentation[c].label;
    expect(screen.getByText(label)).toBeVisible();
    expect(
      screen.getByRole('img', { name: `Evidence classification: ${label}` }),
    ).toBeInTheDocument();
  });

  it('badge glyph is decorative; StateGlyph alone has a text alternative', () => {
    const { container } = render(<VerdictBadge verdict="VIOLATION" />);
    expect(container.querySelector('svg')).toHaveAttribute(
      'aria-hidden',
      'true',
    );
    render(<StateGlyph state={{ domain: 'verdict', value: 'PENDING' }} />);
    expect(screen.getByRole('img', { name: 'Pending' })).toBeInTheDocument();
  });

  it('ProvenanceSeal states are distinguishable by text and glyph', () => {
    const { container, rerender } = render(<ProvenanceSeal trust="verified" />);
    expect(screen.getByText('Verified provenance')).toBeVisible();
    expect(container.querySelector('svg')).toHaveAttribute(
      'data-dashed',
      'false',
    );
    rerender(<ProvenanceSeal trust="unverified" detail="label only" />);
    expect(screen.getByText('Unverified provenance')).toBeVisible();
    expect(screen.getByText('label only')).toBeVisible();
    expect(container.querySelector('svg')).toHaveAttribute(
      'data-mark',
      'crack',
    );
  });
});

describe('IdChip', () => {
  const full = 'exe_01HZX3K9Q2VWXYZABCDEFGH123';

  it('truncates visibly but exposes the full id to assistive tech', () => {
    const { container } = render(<IdChip value={full} label="Execution id" />);
    expect(container.querySelector('.hg-idchip')).toHaveAttribute(
      'data-truncated',
      'true',
    );
    expect(screen.getByText(`Execution id: ${full}`)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: `Copy Execution id ${full}` }),
    ).toBeInTheDocument();
    expect(container.querySelector('code')).toHaveAttribute('title', full);
  });

  it('does not truncate short ids and can hide the copy button', () => {
    expect(truncateId('exe_1', 16)).toBe('exe_1');
    expect(truncateId(full, 16)).toHaveLength(16);
    render(<IdChip value="exe_1" copyable={false} />);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('PanelFrame / ClaimOutcomePanels', () => {
  it('labels each variant with its source text', () => {
    render(
      <ClaimOutcomePanels
        reported={{ title: 'Reported' }}
        verified={{ title: 'Verified', verdict: 'VIOLATION' }}
      />,
    );
    const reported = screen.getByRole('region', { name: 'Reported' });
    const verified = screen.getByRole('region', { name: 'Verified' });
    expect(
      within(reported).getByText('Self-reported · unverified'),
    ).toBeVisible();
    expect(within(verified).getByText('Independently verified')).toBeVisible();
    expect(reported).toHaveAttribute('data-variant', 'reported-claim');
    expect(verified).toHaveAttribute('data-variant', 'verified-outcome');
    expect(
      within(verified).getByRole('img', { name: 'Verdict: Violation' }),
    ).toBeVisible();
    // Reported panel is source-ordered first so it stacks first on narrow screens.
    expect(reported.compareDocumentPosition(verified)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });

  it('exposes the verdict on the verified frame so its colour follows the verdict', () => {
    render(
      <ClaimOutcomePanels
        reported={{ title: 'Reported' }}
        verified={{ title: 'Verified', verdict: 'VIOLATION' }}
      />,
    );
    expect(screen.getByRole('region', { name: 'Verified' })).toHaveAttribute(
      'data-verdict',
      'VIOLATION',
    );
    expect(
      screen.getByRole('region', { name: 'Reported' }),
    ).not.toHaveAttribute('data-verdict');
  });
});

describe('LabNotice', () => {
  it('renders label text as a named note', () => {
    render(<LabNotice kind="accelerated-lab-time" />);
    expect(
      screen.getByRole('note', { name: 'Laboratory time, accelerated' }),
    ).toBeVisible();
  });
});

describe('integration primitives', () => {
  it('ReactFlowNodeFrame exposes state as data attributes and text', () => {
    const { container } = render(
      <ReactFlowNodeFrame
        state={{ domain: 'observationStatus', value: 'superseded' }}
        kind="Observation"
        title="Node"
        recordId="obs_01"
      />,
    );
    const node = container.querySelector('.hg-node');
    expect(node).toHaveAttribute('data-state', 'superseded');
    expect(node).toHaveClass('hg-fx-fade');
    expect(screen.getByText('Superseded')).toBeVisible();
  });

  it('TimelineRow button is keyboard operable and reports pressed state', () => {
    let n = 0;
    render(
      <ol>
        <TimelineRow
          timestamp="2025-01-01T00:00:00Z"
          marker={{ domain: 'observationType', value: 'provisional_negative' }}
          selected
          onSelect={() => n++}
        >
          event
        </TimelineRow>
      </ol>,
    );
    const btn = screen.getByRole('button', { pressed: true });
    fireEvent.click(btn);
    expect(n).toBe(1);
    expect(screen.getByRole('listitem')).toHaveClass('hg-fx-pulse');
  });
});

describe('DesignSpecimen and routing', () => {
  it('is labelled as not product data and renders every state by iteration', () => {
    render(<DesignSpecimen />);
    expect(
      screen.getByText('Design system specimen — not product data'),
    ).toBeVisible();
    for (const v of VERDICT_VALUES) {
      expect(
        screen.getAllByRole('img', {
          name: `Verdict: ${verdictPresentation[v].label}`,
        }).length,
      ).toBeGreaterThan(0);
    }
    for (const a of CLAIM_ALIGNMENT_VALUES) {
      expect(
        screen.getAllByRole('img', {
          name: `Claim alignment: ${alignmentPresentation[a].label}`,
        }).length,
      ).toBeGreaterThan(0);
    }
  });

  it('motion toggle sets data-motion="reduced" on the specimen root', () => {
    const { container } = render(<DesignSpecimen />);
    const root = container.querySelector('.hg-specimen');
    expect(root).toHaveAttribute('data-motion', 'full');
    fireEvent.click(screen.getByLabelText(/Reduce motion/));
    expect(root).toHaveAttribute('data-motion', 'reduced');
  });

  it('App shows the investigation by default and the specimen at #/design-system', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new TypeError('offline'))),
    );
    const client = new QueryClient();
    window.location.hash = '';
    const { unmount } = render(
      <QueryClientProvider client={client}>
        <App />
      </QueryClientProvider>,
    );
    expect(
      screen.getByRole('button', { name: 'Investigate the Claim' }),
    ).toBeVisible();
    expect(
      screen.getByRole('link', { name: 'Design system specimen' }),
    ).toHaveAttribute('href', '#/design-system');
    unmount();
    window.location.hash = '#/design-system';
    render(<App />);
    expect(
      screen.getByText('Design system specimen — not product data'),
    ).toBeVisible();
    window.location.hash = '';
    vi.unstubAllGlobals();
  });
});
