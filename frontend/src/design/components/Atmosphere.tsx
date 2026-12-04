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
    </div>
  );
}
