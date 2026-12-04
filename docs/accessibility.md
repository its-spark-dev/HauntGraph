# Accessibility (Task 18.1, R7)

Scope: the Investigation Interface in Chromium. This file says what is checked
by automated tests, what was checked by hand, the keyboard map, and what is
**not** covered.

## Automated checks

| Check | Where |
| --- | --- |
| Keyboard-only walk of the demo workflow (Tab and Enter only): Run Buggy, Run Corrected, select an Execution, a Finding and a graph node, Compare, open a stored comparison, return. At 1440px and 375px. | `frontend/e2e/accessibility_smoke.spec.ts` |
| Focus enters the Evidence Inspector on selection; Escape returns it to the control (or graph node) that made the selection | `accessibility_smoke.spec.ts`, `inspection_and_timeline.spec.ts` |
| Focus lands on the page heading (`h1`) after a hash route change; the document title and live region name the page; the heading is described by the page's own sentence | `accessibility_smoke.spec.ts` |
| Every interactive element has an accessible name (axe name rules plus an independent enumeration of buttons, links, inputs, summaries and `[tabindex]` elements) | `accessibility_smoke.spec.ts` |
| One `main` landmark, unique landmark names, no duplicate ids, valid ARIA | `accessibility_smoke.spec.ts` |
| Graph text alternative (a closed `details` opened by keyboard) lists every node and edge; the timeline is a named ordered list whose rows carry their record id and time basis | `accessibility_smoke.spec.ts` |
| Verdict and alignment each show visible text, an accessible name and a glyph (shape and mark); different states have different glyphs; also with `?halloween=off` | `accessibility_smoke.spec.ts` (and `theme_off.spec.ts`) |
| Reduced motion: no running CSS animation or transition, meaning still stated in text | `accessibility_smoke.spec.ts`, `accessibility.spec.ts`, `src/design/reducedMotion.test.ts` |
| Live-region announcements: run start, run finish, result (verdict, alignment, reported status), comparison start and loaded, stored comparison loaded, route change, failed run | `accessibility_smoke.spec.ts`, `src/investigation/announcer.test.tsx` |
| Errors are `role="alert"` with plain text: backend unavailable (e2e, network failure), 429 and 503 at_capacity (real limit backends), every error kind (unit) | `accessibility_smoke.spec.ts`, `limits.spec.ts`, `announcer.test.tsx` |
| axe WCAG 2 A/AA, computed colour contrast (worst case over gradients and animated opacity), graph Tab stops, Spectral_View, timeline, inspector, before/after | `accessibility.spec.ts` |

The only place a test makes the network fail is the "unavailable backend" test.
It aborts requests in the browser; the real backend cannot be "down" while it
serves the test.

## Keyboard map

| Keys | Action |
| --- | --- |
| Tab / Shift+Tab | Move through buttons, links, inputs, graph nodes and edges, timeline rows |
| Enter or Space | Activate the focused button or link; on a graph node, inspect it |
| Escape (focus inside the Evidence Inspector) | Return focus to the control or graph node that selected the record |
| Enter on `Back to where I selected this (Esc)` | Same as Escape |
| Enter on the `Graph as text` summary | Open or close the text version of the graph |
| Enter or Space on any detail summary (`Evidence records…`, `More backing detail…`, `How the order is decided`, `Exact record time and sequence`, `Field-by-field table…`, `Manifest equivalence…`) | Open or close that collapsible section (native `<details>/<summary>`) |
| Enter or Space on `Show complete graph (…)` / `Show key evidence path only` | Switch the evidence graph between the key evidence path and the complete graph |
| Enter on `Go to the comparison details` | Move focus to the "What changed between the runs" heading |
| Enter in `Show timeline as of ingestion_seq` | Show the historical timeline; `Back to current timeline` returns, and focus stays in the form |

Ways to select a record without the mouse:

- Execution: `Inspect execution <id>` button in the run report, or its graph node.
- Finding: `Inspect finding <id>` button (inside the `Evidence records` or `More backing detail` section), a timeline row, or its graph node.
- Graph node: Tab to the node, Enter.

## Announcements

One polite live region (`data-testid="announcer"`, `role="status"`) is mounted
once at the app root. Messages are queued so none is dropped:

- `Running Buggy scenario.` then `Buggy scenario finished. Loading its evidence.` then `Buggy result loaded. Verdict VIOLATION. Claim alignment OVERCLAIM. The agent reported SUCCESS.`
- `Comparing runs.` then `Fix re-test comparison loaded. <heading>`
- `stored comparison page` on route change, `Stored comparison loaded.`
- On failure: `Buggy scenario failed. <title>. <detail>`, plus the visible `role="alert"` notice.

The Run and Compare buttons use `aria-disabled` while a request is pending
(not `disabled`), so keyboard focus stays on the button.

## Defects found and fixed in this task

1. Two `Spectral_View` regions and two `Timeline` regions (one per run) had the same name. They now say which run (`Spectral_View, Buggy run`, `Timeline, Buggy run`).
2. After Compare, the pressed button was replaced by the result and focus fell to the page. Focus now moves to the result heading.
3. After `Back to current timeline`, the pressed button was removed and focus was lost. Focus now moves to the input.
4. Run buttons became `disabled` while running, which can drop focus. They use `aria-disabled`.
5. No announcement for run start, finish, result or comparison. Added.
6. Route changes did not move focus or change the title. They do now.
7. The design-system specimen page had no `main` landmark.
8. There was no keyboard-reachable control to select an Execution outside the graph. Added `Inspect execution <id>`.
9. Returning focus to a control or graph node is retried over the next frames until focus is really accepted (hardening for the intermittent `inspection_and_timeline.spec.ts` failure; that failure was not reproduced, so this is not a confirmed root cause).

## Usability polish: structure changes

- Detail is in native `<details>/<summary>` sections, closed by default. Everything stays in the
  DOM, and the `Inspect …` buttons work once a section is open. The summaries are keyboard stops
  with a visible focus ring.
- New page order on the investigation page: `h1` → tagline and purpose → laboratory notice → run
  controls → (after both runs) `h2 Before and after` → each run report (`h2`, then a
  visually hidden `h3 "<run>: what happened"` for the one-sentence result, then the panels). The
  record lists inside `Evidence records` use `h4`. There is still one `main` and one `h1`.
- The evidence graph shows the key evidence path by default. The graph region's accessible name
  says whether it is the key path or the complete graph, with node and edge counts. `Graph as text`
  always lists the complete graph. The zoom controls are named `Graph zoom and fit controls` and
  contain React Flow's named `Zoom In`, `Zoom Out` and `Fit View` buttons.
- Fixed: React Flow's default Space-to-pan key (`panActivationKeyCode`) listens on the whole
  document. While a graph was mounted it stopped Space from opening or closing every `<summary>` on
  the page. It is now off; panning still works by drag, scroll and the controls.
- Timeline rows read in plain words (for example "Agent called persist_report (attempt 1) — rolled
  back"). Each row has an `Exact record time and sequence` disclosure with the logical timestamp,
  `time_basis`, `ingestion_seq`, and the stored kind and label. The row button's description still
  carries the time basis for screen readers.
- At widths under 720px, the run description ("Fault injection on, seed 1234 …") is visually
  hidden but still read by screen readers.

## Halloween identity: structure changes

- New decorative nodes are all `aria-hidden`: `.hg-atmosphere` (fixed, `pointer-events: none`), the
  `SpectralTrace`, `GhostOutline`, `ForensicLens`, `EvidenceChain`, `VerifiedSeal` motifs, and the CSS
  pseudo-elements (timeline markers, interference boundary, section dots). None is focusable.
- The `h1` is still the single `HauntGraph` heading (its text is uppercased by CSS only) and is still
  described by the lede, which now starts with the plain purpose sentence and keeps the "compares what an
  agent reports with what an independent check can observe" sentence. At <=480px the second and third
  sentences are visually hidden but still read.
- New text: investigation messages in `.rs__state` (two spans with test ids), "Ghost layer" and
  "Independent witness" captions in the Spectral_View, the before/after "Exposed phantom" line, and a
  Git-versus-behaviour note on the verified comparison. All are real text, not generated content.
- Contrast: tokens re-checked by `contrast.test.ts` (4.5:1 text, 3:1 UI) and the computed worst-gradient
  check; thresholds unchanged. Reveal and glow animations never touch opacity (the check reads animated
  opacity at its worst value).
- Motion: every effect animation is finite (1 to 3 iterations); `prefers-reduced-motion` and
  `data-motion="reduced"` still set `animation: none; transition: none` for everything.

## Manual pass

**Status: not yet performed by a person.** This task was done by an automated agent that has no screen reader, no display to look at and no OS settings access. The list below is the checklist for the human pass. Tick it off and date it here when done.

- [ ] Tab order follows reading order on the investigation page and the stored comparison page; no keyboard trap; the focus ring is visible on buttons, graph nodes, timeline rows and the inspector.
- [ ] Browser zoom to 200% and 400%: content reflows; tables and the graph scroll inside their own regions, not the page.
- [ ] OS "Reduce motion" on: nothing pulses, flickers or drifts. (The automated test emulates the media query; it does not read the OS setting.)
- [ ] Grayscale rendering: every verdict and alignment is still distinguishable by label and glyph.
- [ ] VoiceOver (Safari and Chrome on macOS): run the Buggy scenario and listen to the announcements; select a Finding and a graph node; Escape back; open a stored comparison and hear the page heading.
- [ ] Windows High Contrast / forced colors: glyphs and focus rings remain visible.

## Known limitations
- The former 375px limitation (OVERCLAIM explanation below the first viewport) is closed; `usability.spec`
  asserts it.

- **No screen reader was run.** I did not run VoiceOver, NVDA, JAWS or TalkBack. Accessible names, roles and live-region text are verified through the browser's accessibility tree and axe, which is not the same as hearing them. Announcement wording and ordering are untested with real speech output.
- **Chromium only.** Firefox and WebKit are not run. Focus behaviour of `summary`, `tabindex` and SVG elements differs between engines.
- No touch-screen or switch-control testing.
- The `Retry` button in an error notice is removed when the retry starts, so focus falls to the page until the result appears; the result is announced.
- React Flow's own controls (zoom buttons) are reachable but are not part of the evidence walk.
- Colour contrast is computed by a test script (`accessibility.spec.ts`) with worst-case gradient stops; it does not cover images or states not rendered by the real Fault_Lab scenarios.
## Phase 2 and 3 additions
Decorative layers (`.hg-atmosphere` and its motes, `.spx__scan`, `.ba__ghost`, `.ba__seal`, attempt chips)
are `aria-hidden`; attempt chips repeat words that a screen-reader-only line already states. Scanlines lie
behind content, so computed contrast is unchanged. Reduced motion removes all animation and hides motes.
The disclosures added (Full notice, Facts behind this result, Equivalence and fix provenance) are native
`<details>`, keyboard operable, with a summary of at least 24 px. axe (WCAG 2 A/AA) is run on the
two-run page in `e2e/phase2_cinematic.spec.ts` and on every existing accessibility spec.

P1.2 (2026-12-04): each Evidence Trail step's record buttons are inside a native `<details>` ("Open N records",
summary at least 32 px, keyboard operable). The step's secondary line is screen-reader-only at 600px and below.
At 600px and below the timeline row's id chip is not displayed; the row button still selects the record and the
inspector prints its id. Closed disclosures are a single summary row. axe, contrast and keyboard specs are unchanged and pass.
