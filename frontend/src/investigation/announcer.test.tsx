import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import { LiveAnnouncer } from './LiveAnnouncer';
import { announce, resetAnnouncer } from './announcer';
import { ErrorNotice } from './StatusViews';

beforeEach(() => {
  vi.useFakeTimers();
  resetAnnouncer();
});
afterEach(() => {
  resetAnnouncer();
  vi.useRealTimers();
});

describe('LiveAnnouncer', () => {
  it('is one polite status region that is present before any message', () => {
    render(<LiveAnnouncer />);
    const region = screen.getByRole('status');
    expect(region).toHaveAttribute('aria-live', 'polite');
    expect(region).toHaveTextContent('');
  });

  it('speaks queued messages in order, none dropped, and repeats are re-announced', () => {
    render(<LiveAnnouncer />);
    const region = screen.getByRole('status');
    const seen: string[] = [];
    let cleared = true;
    const sample = () => {
      const t = region.textContent ?? '';
      if (t === '') cleared = true;
      else if (cleared || seen.at(-1) !== t) {
        seen.push(t);
        cleared = false;
      }
    };
    act(() => {
      announce('Running Buggy scenario.');
      announce('Buggy scenario finished.');
      announce('Buggy scenario finished.');
    });
    for (let i = 0; i < 60; i++) {
      act(() => {
        vi.advanceTimersByTime(10);
      });
      sample();
    }
    expect(seen).toEqual([
      'Running Buggy scenario.',
      'Buggy scenario finished.',
      'Buggy scenario finished.',
    ]);
  });
});

describe('ErrorNotice is an alert with plain-language text for each failure', () => {
  const cases: [number | null, string | null, string, RegExp][] = [
    [null, null, 'Backend unavailable', /did not answer/],
    [429, 'rate_limited', 'Too many requests', /rate limiting/],
    [503, 'at_capacity', 'Demo is at capacity', /in progress/],
    [503, 'demo_storage_full', 'Demo storage is full', /limit/],
  ];
  it.each(cases)('status %s code %s', (status, code, title, detail) => {
    render(
      <ErrorNotice
        error={
          new ApiError({ message: 'm', status, code, retryAfterSeconds: 2 })
        }
        onRetry={() => undefined}
      />,
    );
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent(title);
    expect(alert).toHaveTextContent(detail);
  });
});
