# HauntGraph visual identity: the haunted forensic observatory

Status: Task 20.3 follow-up (Halloween visual identity). Presentation only.
No backend, API, provenance or verdict logic is touched. Tokens live in
`frontend/src/design/tokens.ts` (single source; `tokens.css` is generated).

## 1. Idea

HauntGraph is an instrument, not a toy. A dark observatory at night where an
independent witness watches an agent's claim and shows whether anything stands
behind it. Halloween is atmosphere (violet haze, a ghosted grid, a faint
vignette, spectral linework); forensics is the content (ids, hashes, tables,
diffs stay plain). Every flourish binds to a verification state, and removing
the theme (`?halloween=off`) leaves all meaning in text and glyphs.

Memorable in 3 s: a tracked-caps wordmark, the line "Every success leaves a
trace. Some are ghosts.", and one plain sentence saying what the tool does.

## 2. Palette and semantic status mapping

Surfaces are near-black obsidian with a violet undertone.

| Token                    | Value     | Use                                |
| ------------------------ | --------- | ---------------------------------- |
| surface.sunken           | `#05050a` | wells: graph canvas, code, inputs  |
| surface.base             | `#08080f` | page                               |
| surface.raised           | `#100f1b` | cards, run panels                  |
| surface.overlay          | `#181629` | summaries, notices, hovered rows   |
| text.primary/secondary/muted | `#eeebf8` / `#b9b5d0` / `#948fb0` | all body text |
| border.subtle / strong   | `#2a2742` / `#6f6a9a` | dividers / component edges (3:1) |
| focus.ring               | `#ffd166` | focus only, never a state          |

Semantic colours are stable across the whole app. Colour never stands alone:
every state also has a text label and a glyph shape (`states.ts`).

| Meaning                                | Colour                      | fg        |
| -------------------------------------- | --------------------------- | --------- |
| VERIFIED, verified provenance          | ectoplasmic teal            | `#3fe0b5` |
| VIOLATION                              | ember red-orange            | `#ff7a5c` |
| PENDING                                | muted amber                 | `#e6b85c` |
| INCONCLUSIVE                           | desaturated mauve-violet    | `#b9a0c4` |
| MATCH                                  | moonlight blue-cyan         | `#7cc8ff` |
| OVERCLAIM (the contradiction)          | restrained magenta          | `#eb78f7` |
| UNDERCLAIM                             | ultraviolet                 | `#a597ff` |
| NOT_ASSESSABLE                         | warm bone (see note)        | `#d8cfa8` |
| Ghost layer (agent self-report)        | translucent spectral violet | rgba 157,140,255 |
| Unverified provenance / Hypothesis     | dim amber-copper            | `#e0a96d` |

Note: the coverage tests require delta-E >= 30 between every alignment accent
and every verdict accent, so NOT_ASSESSABLE is bone rather than silver and
INCONCLUSIVE is a grey mauve (a bluer violet fell inside 30 of MATCH).

Four evidence systems must never be mistaken for each other:

1. What the agent claimed: ghost violet, dashed/dotted edges, "Self-reported".
2. What the independent checker observed: solid, high contrast, "Independent".
3. What the engine concluded: the verdict/alignment badges and result sentence.
4. What Git can establish about the source change: provenance seal and the
   fix-case panel. A Git-verified source change is not by itself proof that
   behaviour satisfies every contract; the retest verdict is the behavioural
   evidence. The comparison copy says so.

## 3. Typography

System and local stacks only (no remote fonts).

- Wordmark: `HAUNTGRAPH`, 600 weight, 0.34em tracking, uppercase via CSS (the
  DOM text stays "HauntGraph" for assistive tech and tests).
- Tagline: serif italic (`--hg-font-serif`: Iowan Old Style, Palatino,
  Georgia). The only serif in the app.
- Section titles: UI sans 650. Labels: 0.8125rem caps with 0.06em tracking.
- Verdict and alignment values: UI sans, 700, uppercase, 0.08em tracking.
- Ids, hashes, timestamps, code: monospace, unchanged.

## 4. Atmosphere (decoration only)

One fixed layer `.hg-atmosphere` (aria-hidden, `pointer-events: none`,
`z-index: -1`, behind all content), made of static CSS gradients:

- a violet haze top-left and a deeper ultraviolet pool bottom-right,
- a ghosted investigative grid (1px lines at 5-6 % alpha) masked to fade out,
- a vignette, and a faint SVG-noise grain (data URI, tiny).

Nothing animates continuously and no blur/filter is used. Lightest haze stays
below `#14122a`, so every text colour keeps at least 7:1 on it (worst case is
the surface.overlay tone, already covered by contrast tests). At widths below
720 px the grid and grain are removed. `?halloween=off` removes the layer
(`body[data-halloween=off] .hg-atmosphere { display: none }`).

## 5. Surface hierarchy (six layers)

1. Void: page + atmosphere.
2. Run panel (`inv-run`): `surface.raised`, 1px subtle border, inner highlight.
3. Summary (`rs`, `ba`): `surface.overlay`; the result summary carries the
   state accent as a 4px left rule and the only strong glow on the page.
4. Claim vs outcome panels: ghost (dashed, violet) vs solid (verdict hue,
   1px). No glow.
5. Records and cards (`inv-card`): `surface.base`, 1px subtle border.
6. Wells: `surface.sunken` for graph canvas, code, inputs.

Rules: one border per level; nested containers never repeat the same neon
outline; strongest emphasis only on the central contradiction (the OVERCLAIM
summary and Spectral banner). Named glows are geometry tokens (`glow.soft`
`0 0 10px`, `glow.medium` `0 0 16px 1px`, `glow.strong` `0 0 28px 2px`); each
use site adds the state tint with `color-mix(... var(--hg-s-fg) 28/38/48% ...)`,
because a `var()` inside a root token would resolve at `:root`. Soft: hover and
selection. Medium: severe verdict badge, selected node. Strong: the stored
contradiction only. The central contradiction keeps thick, solid, non-colour
frames (border >= 3px; double outline on graph nodes) as required by the
accessibility specs.

## 6. Iconography and motifs

Inline SVG, `currentColor`, 24-unit grid, in `frontend/src/design/components/Motifs.tsx`:
spectral trace (brand), ghost outline, forensic lens, evidence chain, verified
seal. Decorative uses are `aria-hidden`; the existing state glyphs
(`states.ts`) remain the meaningful, labelled symbols.

## 7. State presentation

| State                       | Message (only when the stored state matches)                | Treatment |
| --------------------------- | ----------------------------------------------------------- | --------- |
| OVERCLAIM                   | A phantom success has been exposed.                         | magenta rule + strong glow, dashed ghost panel |
| MATCH                       | No phantom detected. The claim matches the evidence.        | blue rule, calm, no glow |
| UNDERCLAIM                  | The agent reported less than the evidence shows.            | ultraviolet rule |
| NOT_ASSESSABLE              | The claim cannot be compared with the evidence yet.         | silver dotted rule |
| VERIFIED                    | The independent witness confirmed the required outcome.     | teal |
| VIOLATION                   | The independent witness found a broken outcome.             | ember |
| PENDING                     | The investigation is still gathering evidence.              | amber dashed |
| INCONCLUSIVE                | The available evidence cannot establish a verdict.          | violet dotted |

Provenance: VERIFIED PROVENANCE = intact solid teal seal; UNVERIFIED
PROVENANCE = cracked dashed amber seal. Origin: LIVE (filled dot), RECORDED
(replay glyph, dashed), laboratory FIXTURE (notice with lines glyph).
Git-confirmed repair uses the seal and "Git-verified development repair"
heading; the unverified control keeps the dashed "existing implementations
compared (unverified)" panel. `fixLabeling` rules are unchanged.

## 8. Motion

Short and purposeful: hover/focus transitions 120 ms; section reveal 280 ms
(opacity + 6px translate, once); state glow once on appearance; selected path
highlight transition; spectral reveal fade. All effect animations are finite
(1-3 iterations); none flash, loop, or touch text opacity. Nothing delays
results or shifts layout. `prefers-reduced-motion: reduce` and
`data-motion="reduced"` set `animation: none; transition: none` globally.

## 9. Responsive rules

1440/1920: 72rem content, hero beside the lede. 768: single column panels.
375: compact wordmark, one-line tagline, three-line explanation; notice and
badges shrink; the result sentence and the OVERCLAIM explanation must fit in
the first 375x812 viewport after Run Buggy (asserted in e2e). No horizontal
page scroll; tables and graph scroll inside their own wrappers.

## 10. Accessibility rules

WCAG 2 A/AA, same thresholds as the existing axe and computed-contrast checks
(4.5:1, large text 3:1, worst gradient stop). Visible 3px focus ring on every
control. Decorative layers are aria-hidden and outside the ancestor chain of
text. Disclosures remain native `<details>`. Colour is never the only carrier.

## 11. Anti-pattern guard

No pumpkins, bats, skulls, dripping, novelty fonts, jump scares, flicker,
glitch loops, continuous blur, stacked neon outlines, remote assets, or
decorative colour on an element that is not bound to a state. Copy never
hardcodes a result and never replaces an exact term (SUCCESS, VERIFIED,
VIOLATION, PENDING, INCONCLUSIVE, MATCH, OVERCLAIM, UNDERCLAIM,
NOT_ASSESSABLE, verified_git, unverified, LIVE, RECORDED, FIXTURE).
## 12. Phase 2 and 3 effects (P1, P2): state binding, reduced motion, theme-off
Every effect below is decoration bound to a state that the API returned. Meaning stays in text, glyph
and line style. Under `prefers-reduced-motion` or `data-motion="reduced"` the global rule removes all
animation, so each element shows its final state at once. `?halloween=off` removes the decoration.
| Effect | Bound to | Motion | Reduced motion | Theme-off |
|---|---|---|---|---|
| Before/after resolution (`.ba[data-resolution]`: interference band, beam, verified seal bar, commit chip) | Only when the stored before run is VIOLATION/OVERCLAIM and the after run is VERIFIED/MATCH (and equivalence is not false). The block mounts only after all four queries have data. | 400-900 ms, transform and opacity of decoration only, once | Final state, no motion | Bands, beam and seal hidden; glow removed |
| Attempt chips (`.ba__attempt`) | Real tool invocations (attempt number, outcome); dashed for rolled back or failed, solid for committed | none | same | kept (they are content) |
| Progress stage pop (`.ip__mark`) | A stage becoming `done` | 360 ms scale, once | none | none |
| Reveal completion sweep (`.rr[data-complete]::after`) | Reveal Reality completed | 700 ms scaleX, once | static line | hidden |
| One selection treatment | Selected record id: focus-ring bar on timeline row, trail record, backing record, graph node | none | same | kept |
| Scanlines (`.spx__scan`) | The Spectral_View lens, any presentation | none (static) | same | hidden |
| Motes (`.hg-mote`, 10) | Atmosphere only (not state) | transform drift 46-70 s, constant opacity 0.28 | hidden | not rendered, hidden by CSS |
| Evidence-path illumination (`.hg-path-edge`) | Edges `/graph` returned between the key evidence nodes (`keyPath.ts`) | stroke-opacity 0.25 to 1 over 1.2 s, in /graph order, once | static highlight | stroke reset |
| Surface depth and light cone | Tier: run article, showcase, before/after (tier 1); Spectral_View (signature); contradiction banner and verified side get the strongest emphasis | none | same | removed |
Rules kept: scanlines sit behind content (`z-index: -1` in an isolated `.spx`), never over text. Motes
are in the aria-hidden, pointer-events-none atmosphere layer, hidden below 720 px. No canvas, no
requestAnimationFrame loop, no filter or blur, no flashing. Positions are a fixed table (no random).

## Ambient ghosts and the semantic icon family

Icons: see `ICON_PATHS` in `frontend/src/design/states.ts`. One 24x24 grid, one
stroke weight, legible at 14 to 18px, distinguishable by silhouette.
Ghosts: three original silhouettes (rounded head, hem, two eyes), pale
white / lavender / mint at 10% opacity, 42 to 66px, 24 to 33s transform-only
float with fixed negative delays, inside the aria-hidden `.hg-atmosphere`
layer. Hidden below 1280px, under `?halloween=off`; frozen under reduced motion.
