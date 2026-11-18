import { useSyncExternalStore } from 'react';

/**
 * One app-wide polite live region (see LiveAnnouncer). Any component can call
 * `announce(text)` to tell assistive technology about a state change that
 * has no focus move: a run starting or finishing, a comparison loading.
 *
 * Live regions only speak when their text CHANGES, so repeating a message
 * clears the region first and sets the text on the next tick.
 */
interface Snapshot {
  text: string;
}
let snapshot: Snapshot = { text: '' };
const listeners = new Set<() => void>();
const queue: string[] = [];
let timer: ReturnType<typeof setTimeout> | undefined;
/** Gap between messages, so a screen reader sees each text change. */
const GAP_MS = 120;

const emit = () => listeners.forEach((l) => l());

function pump() {
  if (timer !== undefined) return;
  const next = queue.shift();
  if (next === undefined) return;
  // Clear first so repeating the same text is still a change.
  snapshot = { text: '' };
  emit();
  timer = setTimeout(() => {
    snapshot = { text: next };
    emit();
    timer = setTimeout(() => {
      timer = undefined;
      pump();
    }, GAP_MS);
  }, 20);
}

/** Queue a message. Messages are spoken in order, none is dropped. */
export function announce(text: string): void {
  queue.push(text);
  pump();
}

/** Test helper: clear the region and any pending message. */
export function resetAnnouncer(): void {
  if (timer !== undefined) clearTimeout(timer);
  timer = undefined;
  queue.length = 0;
  snapshot = { text: '' };
  emit();
}

export function useAnnouncement(): string {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => snapshot,
  ).text;
}
