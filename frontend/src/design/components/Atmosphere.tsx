/**
 * The page atmosphere: faint haze, a ghosted investigative grid, a vignette
 * and grain, all static CSS (see `.hg-atmosphere` in design.css). It is
 * decoration only: aria-hidden, no pointer events, behind all content, and
 * removed entirely by `[data-halloween='off']`.
 */
export function Atmosphere() {
  return <div className="hg-atmosphere" aria-hidden="true" />;
}
