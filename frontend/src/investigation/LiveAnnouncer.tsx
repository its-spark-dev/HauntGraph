import { useAnnouncement } from './announcer';

/**
 * The single polite live region. It is mounted once, outside every route, so
 * it exists before its text changes (a requirement for reliable announcement).
 */
export function LiveAnnouncer() {
  const text = useAnnouncement();
  return (
    <div
      className="hg-sr-only"
      role="status"
      aria-live="polite"
      aria-atomic="true"
      data-testid="announcer"
    >
      {text}
    </div>
  );
}
