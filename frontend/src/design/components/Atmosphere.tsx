import type { CSSProperties } from 'react';
/**
 * Fixed set of ghostly motes: deterministic positions (no Math.random), size
 * and drift timing, so every render and every clean clone looks the same.
 * Each is a small CSS-only dot that drifts by `transform` alone.
 */
const MOTES: readonly {
  x: number;
  y: number;
  s: number;
  d: number;
  t: number;
}[] = [
  { x: 8, y: 78, s: 3, d: 46, t: 0 },
  { x: 17, y: 34, s: 2, d: 58, t: -12 },
  { x: 26, y: 90, s: 4, d: 64, t: -30 },
  { x: 38, y: 55, s: 2, d: 52, t: -8 },
  { x: 47, y: 20, s: 3, d: 70, t: -41 },
  { x: 58, y: 84, s: 2, d: 48, t: -19 },
  { x: 69, y: 42, s: 4, d: 62, t: -25 },
  { x: 78, y: 70, s: 2, d: 56, t: -36 },
  { x: 88, y: 28, s: 3, d: 68, t: -5 },
  { x: 94, y: 62, s: 2, d: 50, t: -47 },
];
/**
 * Original minimalist ghost silhouettes (rounded head, flowing hem, two tiny
 * eyes, slightly asymmetric). Drawn on a 48x60 grid, filled by currentColor;
 * the eyes are cut with the page background colour.
 */
const GHOST_BODY: Record<
  'a' | 'b' | 'c',
  { d: string; eyes: [number, number][] }
> = {
  a: {
    d: 'M8 54V24C8 11 15 4 24 4s16 7 16 20v30l-5-4.5-5 4.5-5.5-4.5L19 54l-5-4z',
    eyes: [
      [19, 24],
      [28, 24.6],
    ],
  },
  b: {
    d: 'M10 56C6 40 8 22 17 12 24 4 36 6 39 16c3 10-1 22 1 30 1 5 4 8 4 8l-6-2-5 4-5-5-6 4-5-4z',
    eyes: [
      [22, 20],
      [31, 21],
    ],
  },
  c: {
    d: 'M9 52V28C9 15 16 7 25 7s15 8 15 21v24c-3 1-4-3-7.5-3S29 54 25.5 54 20 49 16.5 49 12 53 9 52z',
    eyes: [
      [20, 27],
      [30, 26.5],
    ],
  },
};
/**
 * Four ambient ghosts, deterministic. They live in the viewport margins
 * beyond the 72rem content column (desktop only, see `.hg-ghost` in
 * design.css), so they never sit over text, controls or evidence. Not tied to
 * any verdict: they are atmosphere, not a signal.
 */
const GHOSTS: readonly {
  v: 'a' | 'b' | 'c';
  side: 'l' | 'r';
  tone: 'white' | 'lavender' | 'mint';
  top: number;
  s: number;
  d: number;
  t: number;
}[] = [
  { v: 'a', side: 'l', tone: 'white', top: 16, s: 66, d: 28, t: -6 },
  { v: 'b', side: 'r', tone: 'lavender', top: 40, s: 50, d: 33, t: -17 },
  { v: 'c', side: 'l', tone: 'mint', top: 64, s: 42, d: 24, t: -11 },
  { v: 'a', side: 'r', tone: 'lavender', top: 80, s: 58, d: 30, t: -23 },
];
/**
 * The page atmosphere: faint haze, a ghosted investigative grid, a vignette
 * and grain, all static CSS (see `.hg-atmosphere` in design.css), plus ten
 * slow drifting motes. It is decoration only: aria-hidden, no pointer events,
 * behind all content, and absent under `?halloween=off` (not rendered, and
 * hidden by CSS if the attribute is set later). Motes are hidden on small
 * screens and under reduced motion; there is no canvas and no
 * requestAnimationFrame loop.
 */
export function Atmosphere() {
  const off =
    typeof document !== 'undefined' &&
    document.body.dataset.halloween === 'off';
  return (
    <div className="hg-atmosphere" aria-hidden="true">
      {off
        ? null
        : MOTES.map((m, i) => (
            <span
              key={i}
              className="hg-mote"
              style={
                {
                  '--mx': `${m.x}%`,
                  '--my': `${m.y}%`,
                  '--ms': `${m.s}px`,
                  '--md': `${m.d}s`,
                  '--mt': `${m.t}s`,
                } as CSSProperties
              }
            />
          ))}
      {off
        ? null
        : GHOSTS.map((g, i) => (
            <svg
              key={`g${i}`}
              className={`hg-ghost hg-ghost--${g.side} hg-ghost--${g.tone}`}
              viewBox="0 0 48 60"
              aria-hidden="true"
              focusable="false"
              data-testid="atmosphere-ghost"
              style={
                {
                  '--gt': `${g.top}%`,
                  '--gs': `${g.s}px`,
                  '--gd': `${g.d}s`,
                  '--gdelay': `${g.t}s`,
                } as CSSProperties
              }
            >
              <path d={GHOST_BODY[g.v].d} fill="currentColor" />
              {GHOST_BODY[g.v].eyes.map(([x, y], j) => (
                <circle
                  key={j}
                  cx={x}
                  cy={y}
                  r="1.9"
                  fill="var(--hg-color-surface-base)"
                />
              ))}
            </svg>
          ))}
    </div>
  );
}
