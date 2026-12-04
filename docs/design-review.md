# Design review checklist (Task 20.3, R7)

Anti-pattern guard from design.md: a Halloween element ships only if it binds to a real
verification state and changes with it. Remove the theme and the meaning must remain.

How this was reviewed: the real stack (backend with `HAUNTGRAPH_LIMITS=unlimited` on temporary
databases, Vite dev server, the seeded Git-verified comparison and the `scripts/demo_arc.py`
repair) was driven by `frontend/e2e/visual_review.spec.ts`, and the PNGs were opened and looked at.
Screenshots are local artifacts only (never committed): `/tmp/hg-visual/before`, `/tmp/hg-visual/after3`
(final). To reproduce:

```
cd frontend
VISUAL_REVIEW=1 VISUAL_DIR=/tmp/hg-visual/<stamp> npx playwright test
```

The harness is skipped by the default run (`playwright.config.ts` ignores it unless `VISUAL_REVIEW` is set).
Captured: desktop 1440x900 before any run, after Buggy run, Spectral OVERCLAIM, Spectral MATCH, live
Compare, stored `verified_git` comparison, demo-arc repair, inspector with a Finding selected, timeline,
375px, 768px, `prefers-reduced-motion`, theme off. Each as viewport and full-page.

## 1. Halloween element to verification state

| Element (class) | Bound state | How it changes with state | Observed |
| --- | --- | --- | --- |
| Phantom overlay (`hg-fx-phantom`, dashed ghost panel/layer) | ClaimAlignment OVERCLAIM, UNDERCLAIM | Reported claim is a dashed translucent ghost; on MATCH the claim is a plain solid card and no phantom class exists | OVERCLAIM: dashed violet claim layer over solid reality. MATCH: solid, no ghost. Asserted by `spectral_three_presentations.spec` |
| Haunting intensity (`hg-fx-haunt`, border weight 1 to 3px) | Verdict severity | VERIFIED 0 (no effect), PENDING 1, INCONCLUSIVE 2, VIOLATION 3 | VIOLATION badge heavy dashed red; VERIFIED badge calm solid green |
| Verified-outcome frame colour (`data-verdict` on `PanelFrame`) | Verdict | Frame border follows the verdict: red VIOLATION, amber PENDING, slate INCONCLUSIVE, green VERIFIED | Fixed in this pass (defect D1). VIOLATION is no longer framed in green |
| Spectral highlight (`hg-fx-highlight`, `spx-node-hl`, double outline in graph) | VIOLATION / OVERCLAIM backing records | Only the failing condition and its backing records are outlined, each with the text "Spectral_View: backs the mismatch"; none on MATCH | Graph nodes outlined with text marker; zero on MATCH |
| Flicker echo (`hg-fx-flicker`) | ToolInvocation rolled_back / failed | Echo outline on that row only; committed has none | Rolled-back row has echo and "Rolled back" label; committed none |
| Seance pulse (`hg-fx-pulse`) | `provisional_negative` observation, PENDING verdict | Dotted double ring on the row/badge | Present on provisional_negative in timeline and badges. No real PENDING path exists in the lab (see "not verified") |
| Fog (`hg-fx-fog`, hatch) | NOT_ASSESSABLE | Hatch fill; MATCH has none | Unit-tested only (no real NOT_ASSESSABLE path) |
| Fading node (`hg-fx-fade`) | Observation superseded / absent | Dashed outline, fading background, text stays opaque | Unit-tested; no superseded observation in the lab runs |
| Solid / cracked seal (`hg-fx-seal-*`) | `fix_evidence_status` verified_git / unverified; Verdict VERIFIED / VIOLATION | Solid filled octagon + check vs dashed octagon + crack, each with "Verified/Unverified provenance" | Stored seed and arc repair show solid seal; live Compare of two existing runs shows dashed amber "Unverified provenance" |
| Timeline row effects | Per row marker state | Border colour takes the row's state colour (defect D6) | Verdict row red dashed, alignment row magenta dashed |
| Body background gradient | None (ambient) | Static, very low contrast, off with theme-off | Kept as a quiet base; removed by theme off |

Nothing on the list is decoration without a state. The only unbound element is the page background
gradient, which is static and carries no meaning.

## 2. Theme-off check

`?halloween=off` sets `<body data-halloween="off">` (`main.tsx`). `design.css` section 6 then removes
animation, shimmer, hatch, echo, glow and the background gradient from every `hg-fx-*` effect.
`frontend/e2e/theme_off.spec.ts` (real backend) asserts with the theme off:

- reported `SUCCESS` and verdict `VIOLATION` / `VERIFIED` as text;
- "Evidence-backed mismatch: OVERCLAIM" and "No verified mismatch" headlines;
- badges `Verdict: Violation`, `Claim alignment: Overclaim`, `Verdict: Verified` as accessible
  names with a visible glyph;
- "Rolled back" in the tool-invocation table;
- no `hg-fx-*` element still animating and no phantom/fog background image;
- on the stored comparison: "Git-verified development repair", `verified_git`, "Git confirmed: Yes",
  equivalence Yes, before VIOLATION / after VERIFIED, and a provenance seal with glyph.

The test was confirmed to fail with the theme left on (about 30 effect elements still animating), so it does
discriminate.

## 3. Review dimensions

| Dimension | Result |
| --- | --- |
| Typography | Humanist sans for UI, monospace for ids/timestamps/digests. Consistent scale. Id chips truncate with full value in the DOM |
| Spacing | Fixed: fix/retest block and timeline rows (D4, D6) |
| Contrast | Tokens unchanged; `contrast.test.ts` and axe (`accessibility.spec`) green with unchanged thresholds |
| Hierarchy | Claimed vs independent panels sit directly under the run heading and fit in the first 1440x900 viewport after a run (D2). One emphasised primary action per state (D8) |
| Ghost vs solid | Dashed translucent violet vs solid framed; labels "Self-reported · unverified" / "Independently verified" |
| Central mismatch in first viewport | Desktop, tablet and 375px yes (375px closed by the identity pass, section 7; asserted in `usability.spec.ts`) |
| Selected record visibility | Inspector scrolls into view on selection; selected row marked with a yellow bar in the timeline and lists |
| Badges | No overlap; long clock badge wraps. Header kind labels in graph nodes wrap by word (D5) |
| Graph and timeline | Nodes no longer overlap (D5). Timeline is a single column at all widths |
| Motion | Only effects bound to states animate; `prefers-reduced-motion` stops all, static patterns remain (captured and asserted by `accessibility.spec`) |
| verified_git vs unverified | Different heading, seal glyph, border style (solid vs dashed) and explicit text; confirmed on stored and live Compare |

## 4. Defects found and fixed

| # | Before | After | Files |
| --- | --- | --- | --- |
| D1 | The "Independently verified" frame had a green border even when the verdict was VIOLATION, which reads as success | Frame colour follows the verdict (`data-verdict`); solid shape unchanged | `design/components/PanelFrame.tsx` (shared primitive), `design/design.css`, test in `design/components.test.tsx` |
| D2 | On each run the fixture notice sat between the heading and the claim/verdict panels, pushing the contradiction to the bottom of the 1440x900 viewport (and off-screen on mobile) | Panels come first, notice directly after them. The contradiction is fully inside the first viewport on desktop | `investigation/ExecutionReport.tsx` |
| D3 | Equivalence table: "Match" broke into "Mat/ch" and field names into "contract_versi/on" | Field and Result columns do not wrap; long digests still wrap | `investigation/Difference.tsx`, `investigation.css` |
| D4 | Fix/retest block had no vertical rhythm; headings and tables touched | Grid with consistent gap | `investigation/Difference.tsx`, `investigation.css` |
| D5 | Evidence graph: nodes overlapped (130px rows for ~170px nodes), highlight outlines collided, headers wrapped mid-word ("OBSERV/ATION"), graph too short | Row 235px, column 310px, nodes 15rem, header wraps by word, graph 36rem (28rem below 720px) | `investigation/EvidenceGraph.tsx`, `investigation.css`, `design/design.css` (`.hg-node__header`), `spectral.css` |
| D6 | Timeline rows with an effect had white (inherited text colour) dashed borders on all sides and clipped | Border takes the state colour, `box-sizing`, margins | `design/design.css` (`TimelineRow` styles, shared) |
| D7 | Spectral relationship list was 11 large cards (about 600px) | One compact line per relation. Same DOM and test ids | `spectral.css`, `SpectralView.tsx` (class only) |
| D8 | First screen had four equal-weight buttons, no primary action | Primary action emphasised (Run Buggy, then Run Corrected, then Compare) | `Investigation.tsx`, `Difference.tsx`, `investigation.css` |
| D9 | As-of timeline input was an unstyled grey box | Styled like other inputs, compact | `ExecutionReport.tsx`, `investigation.css` |
| D10 | Spectral banner glyph squeezed the headline to 4 lines at 375px | Banner stacks under 480px, smaller padding and headline | `spectral.css` |
| D11 | Theme-off hook only covered phantom, fog and flicker | Covers every effect and the background; test added | `design.css`, `main.tsx`, `e2e/theme_off.spec.ts` |

## 5. Not fixed / not verified

- ~~375px: contradiction below the fold~~ Closed in section 7 (compact hero and notice at 375px).
- Stored comparison pages show the two reports first and the fix-evidence section last, following the
  storyboard order. The fix evidence is not in the first viewport.
- The graph uses React Flow's default curved edges; edge crossings remain. The text alternative lists every edge.
- NOT_ASSESSABLE, PENDING, UNDERCLAIM, superseded/absent observations have no real path in the lab, so they were
  reviewed through unit tests and the specimen page, not real-run screenshots.
- Only Chromium was used. No physical device, no grayscale/colour-blindness simulation beyond the existing tests.

## 6. Usability polish (first-time judge)

Goal: a first-time reader understands within about 10 seconds that the agent reported SUCCESS but
an independent check found the database write had failed. All wording comes from the API response
(`src/investigation/humanize.ts`, covered by `humanize.test.ts` and `e2e/usability.spec.ts`).

Screenshots: `VISUAL_REVIEW=1` harness, real stack, `/tmp/hg-visual/usability-before/` and
`/tmp/hg-visual/usability-20261201-021750/` (outside the repository).

| # | Defect found | Fix |
| --- | --- | --- |
| U1 | The header said only "Reported success versus independently verified outcome"; nothing told a newcomer what the tool does | Tagline "Did the AI agent really do what it said it did?" plus a one-sentence purpose |
| U2 | After Run Buggy at 1440x900 the first viewport showed the panels but no sentence linking them, and OVERCLAIM appeared only far below in the Spectral_View | One-sentence result box per run ("The agent reported SUCCESS, but an independent check found no committed row in the report database."), with OVERCLAIM, Phantom Success and VIOLATION each explained in plain words, and the stored tool and check facts. All of it is in the first viewport |
| U3 | Ids, version and Inspect buttons sat above the result | Moved below the panels in a smaller id line. Still present and inspectable |
| U4 | The same records were listed up to four times (Spectral backing, tool table, observation cards, findings, two histories, relationships) | Spectral_View shows the observations behind the mismatch; findings, tool attempts, current records, relationships and history moved into "More backing detail". Tool table, observation cards, findings and evaluation history moved into "Evidence records". Nothing was removed |
| U5 | The graph drew all 10 to 14 nodes with crossing edges | The key evidence path is the default (claim, tool calls, cited observation, finding, current verdict and alignment, execution) with only API edges between them. "Show complete graph" restores everything. Plain kind labels ("Agent tool call", "Independent check"), larger text, a thicker selected outline, named zoom controls |
| U6 | Timeline rows began with raw `2025-01-01T12:00:00Z` timestamps and internal labels | Plain labels; exact time, `time_basis` and `ingestion_seq` are in a per-row disclosure. Notes say these are deterministic laboratory clock values and that the order is not causation |
| U7 | The before/after result was at the very bottom (about 12,000px down) | A "Before and after" summary sits under the run controls once both runs exist (and at the top of a stored comparison): verdict and alignment badges, attempts per run, last independent check, and the stored fix label from `presentFix` |
| U8 | Space on any `<summary>` did nothing while a graph was mounted (React Flow pan key) | `panActivationKeyCode={null}` |

Document scroll height (`document.documentElement.scrollHeight`), before → after:

| State | Before | After |
| --- | --- | --- |
| 1440x900, after Run Buggy | 5,870px | 3,981px (−32%) |
| 1440x900, both runs + Compare | 13,063px | 8,566px (−34%) |
| 1440x900, stored Git-verified comparison | 12,741px | 8,278px (−35%) |
| 768, both runs | 14,850px | 9,105px (−39%) |
| 375, both runs | 27,805px | 13,856px (−50%) |
| 375, stored comparison | 35,338px | 15,159px (−57%) |

Remaining:

- ~~At 375px the OVERCLAIM explanation was only partly visible.~~ Closed in section 7.
- The stored-comparison page still has a short lede ("A stored before and after comparison, opened
  by id"), not the full purpose sentence.
- The key path drops the contract condition node, because its many edges crossed the compact view.
  It is still in the complete graph, in `Graph as text`, and in the Spectral_View condition list.
- The verdict and alignment nodes have no stored edge to the finding, so the key path shows them
  connected only to the execution. No edge is invented.

## 7. Halloween identity: "the haunted forensic observatory"

Specification: `docs/visual-identity.md`. Presentation only: no API, evidence, provenance or verdict
logic changed, and no `data-testid` was removed or renamed. Real-browser review: baseline
`/tmp/hg-visual/halloween-baseline-20261203-162216/`, after
`/tmp/hg-visual/halloween-after-20261203-164756/` (1440x900, 1920x1080, 768, 375, reduced motion,
theme off, stored `verified_git`, live unverified control, graph, timeline). Every PNG was opened and
compared. Chromium only.

### Element to state binding (identity layer)

| Element | Bound to (stored state) | Static meaning that survives theme-off |
| --- | --- | --- |
| Result summary accent rail + glow (`.rs`) | Alignment, else verdict. OVERCLAIM: strong glow; UNDERCLAIM: soft; MATCH: none; NOT_ASSESSABLE: dotted rail; PENDING: dashed; INCONCLUSIVE: dotted | Headline sentence, alignment badge, state message, verdict line |
| State message line (`state-message-*`) | One message per stored alignment and per stored verdict (table in visual-identity.md section 7) | The text itself |
| Spectral ghost layer (dashed violet) | Claim present (always a self-report) | "Self-reported · unverified", dashed frame, ghost glyph |
| Interference boundary (dashed line, alignment colour) | Alignment OVERCLAIM or UNDERCLAIM (`spx__stage--mismatch`) | Mismatch banner, thick solid frame, "Evidence-backed mismatch" |
| Banner glow / thick frame | Mismatch presentation only | Banner text and glyph |
| MATCH banner (calm blue, 1px, no glow) | Alignment MATCH | "No verified mismatch" |
| Dotted frame + hatch | NOT_ASSESSABLE | "insufficient or pending verification" text |
| Before/after rails (dashed ember / solid teal) and "Exposed phantom, then verified outcome" line | Before = VIOLATION + OVERCLAIM, After = VERIFIED + MATCH, and `equivalence_ok` not false | The two badge rows and attempts |
| Fix case left rail (teal solid / amber dashed) | Server fix fields via `presentFix` | Heading, `verified_git`/`unverified`, seal text |
| Git-vs-behaviour note | `presentFix(...).verified` only | The sentence |
| Graph node rails by kind | Stored node kind | Role text and kind label in each node |
| Graph selected-path edges | Edges whose source or target is the selected record | Inspector text |
| Timeline trace markers (hollow = claim, filled = observation/finding, large = verdict/alignment, rotated square = tool call) | Stored event kind | Row text, badges, ids |
| Atmosphere (haze, grid, vignette, grain) | None (ambient). Decoration only, aria-hidden, removed at `?halloween=off` | n/a |
| Wordmark, tagline, motifs | None (brand). Motifs are aria-hidden | n/a |

### Removal-of-theme check

`theme_off.spec.ts` (both tests) passes unchanged. With `data-halloween="off"` the atmosphere, glows,
reveal animation, hero rule, section markers, interference boundary and timeline marker shadows are
removed. The wordmark spacing, serif tagline, borders, badges, glyphs and all text remain. Captured
as `12-theme-off-*.png`.

### Defects found and fixed in this pass

| # | Found by looking | Fix |
| --- | --- | --- |
| H1 | Baseline: flat, one border treatment everywhere, brand is a plain heading, graph nodes triple-outlined | New tokens, surface hierarchy, one border per level, rails by kind, single double-outline for highlighted nodes |
| H2 | 375px: result sentence and OVERCLAIM explanation below the fold | Compact hero, notice and run header at <=480px. `usability.spec` now asserts headline, state message, alignment line and Phantom Success line are inside 375x812, and no horizontal scroll |
| H3 | First attempt thinned the highlighted condition and banner frames to 1-1.5px; `accessibility.spec` (non-colour cue: border >= 3px, solid) and `spectral_three_presentations.spec` (double outline) failed | Kept thick solid frames and the double outline on the central contradiction only. Tests unchanged |
| H4 | Taller hero pushed the reported status below 900px at 1440x900 (`usability.spec`) | Wider lede measure, tighter hero and summary padding |
| H5 | Glow tokens containing `var(--hg-s-fg)` resolve at `:root`, so every glow would be violet | Glow tokens are geometry only; the state tint is applied at each use site |
| H6 | Wordmark focus ring spanned the full row | `width: fit-content` |
| H7 | Dashed claim marker on the timeline looked like a scribble at 9px | Hollow solid marker |
| H8 | Interference line sat under the overlapping ghost layer and was invisible | Drawn on the ghost layer's edge |
| H9 | Opacity keyframes would make the computed-contrast check read worst-case alpha 0 | Reveal uses transform only; no effect animates text opacity |
| H10 | Specimen lacked the new identity | Specimen shows wordmark, motifs, surfaces, glow levels, state messages |

### Known limits of this pass

- Palette distinctness: coverage tests require delta-E >= 30 between alignment accents and verdict
  accents. NOT_ASSESSABLE stayed warm bone and INCONCLUSIVE became a grey mauve to satisfy it, so
  "neutral silver" for NOT_ASSESSABLE was not used.
- The atmosphere layer is outside the ancestor chain the computed-contrast script walks; it is kept
  below a 14% haze lift so text stays well above 7:1 on it by construction, not by measurement.
- PENDING, INCONCLUSIVE, UNDERCLAIM and NOT_ASSESSABLE still have no real lab path. They are covered by
  `stateMessages.test.tsx` (stored-shape responses) and the specimen, not by real-run screenshots.
- No screen reader, no physical device, Chromium only.

Document scroll height after the identity pass (before = section 6 "after"): 1440 after Run Buggy
3,981 -> 4,053px; both runs + Compare 8,566 -> 8,739px; stored Git-verified 8,278 -> 8,465px; 768 both
runs 9,105 -> 9,330px; 375 both runs 13,876 -> 13,426px; 375 stored 15,179 -> 14,544px.

## Phase 1 (P0) additions, 2026-12-04

- Landing: "YOUR AI SAID SUCCESS." with the primary CTA "Investigate the Claim" (the existing `run-buggy` button and one POST).
- Investigation progress: five stages derived only from query data plus one real interaction (see `src/investigation/progress.ts`). Drawn inside the first report, under the claim and verdict panels, so the 1440x900 first-screen result test still holds.
- Reveal Reality inside the Spectral_View, Evidence Trail above it, and a recorded repair showcase on stored Git-verified comparisons. The Kiro steps appear only when the API's before change_reference starts with the documented commit 833f198; they are labelled RECORDED, NOT LIVE.
- The main page cannot discover a stored comparison id from the API, so the showcase is only on `#/compare/<id>`.
## Phase 2 and 3 additions (P1, P2), 2026-12-04
### Element to state table
| Element | State it binds to | Stored source |
|---|---|---|
| `.ba[data-resolution='exposed-verified']` resolution | before VIOLATION/OVERCLAIM, after VERIFIED/MATCH | `/verdict` of both runs, `/fix-retest` equivalence |
| `.ba__attempt` chips | tool outcome per attempt | `/evidence` tool_invocations |
| `.ba__prov` (fix_case, fix_evidence_status, git_confirmed, equivalence) | stored comparison fields, labelled by `presentFix` | `/fix-retest/{id}` |
| `.hg-notice__more` "Full notice" | fixture / recorded identity stays visible, long text one action away | `fixture_notice`, `d.is_fixture` |
| `.rs__more` "Facts behind this result" | verdict sentence and facts folded; headline, state message, alignment and Phantom lines stay visible | `/verdict`, `/evidence` |
| `.spx__scan` scanlines | Spectral_View lens is open | alignment |
| `.hg-mote` | none (atmosphere) | none |
| `.hg-path-edge` | edge is in the key evidence path | `/graph` edges |
### Defects found and fixed
| # | Defect | Fix |
|---|---|---|
| P1 | Compact notice with its own summary line made pages taller, not shorter | Summary sits on the same row as the notice text |
| P2 | Provenance disclosure box was 70 px tall when closed | Smaller summary padding |
| P3 | Theme-off kept the verified-side glow (selector specificity) | Raised the theme-off selector |
| P4 | My idle-animation assertion counted the existing state effects as new | The test compares against the known effect names and counts motes separately |
### P1.2 Remove redundant information (finished 2026-12-04, evening)
What changed (frontend only, no API semantics):
- One primary explanation per run: `ResultSummary` (headline, state message, OVERCLAIM line, Phantom line) now flows as one block (`.rs__explain`) instead of three stacked paragraphs. The Spectral banner for OVERCLAIM is the headline label only (its re-explaining sentence is gone); UNDERCLAIM/MATCH keep one short sentence; NOT_ASSESSABLE keeps its reason. `reveal-summary` is unchanged (a short label). The "What changed between the runs" text is now `Before: VIOLATION / OVERCLAIM. After: VERIFIED / MATCH.` (tool outcomes and observation counts stay in the field table below it). Evidence Trail intro is one short line.
- Duplicate listings: the Spectral "Independent observations" list moved into the existing `spectral-more` disclosure (its summary now counts observations, other records and relationships). The Evidence Trail stays the default readable summary; each step's record buttons sit under "Open N records". Evidence records, comparison details and the timeline "How the order is decided" are closed by default as before. The timeline and graph are kept; timeline rows keep their detail on the row's line, the graph canvas is 24rem (20rem on phones).
- Ids: inside a run, id chips are 0.75rem secondary text. At 600px and below the timeline row's id chip is hidden; selecting the row prints the id in the inspector and the row keeps `data-record-id`. Nothing was removed from the DOM at desktop widths.
- Notices: `aside.hg-notice[data-kind]` elements stay one per context. Closed disclosures are one summary row (the 70 px box was content-box padding on a min-height).
- Progress stages at 900px and below are one row each; layer headings in the Spectral stage share a row.

Tests changed (one, e2e; no unit test changed):
| Test | Asserted before | Asserts now | Why the guarantee is unchanged |
|---|---|---|---|
| `phase1_investigation.spec.ts` "trail steps are built from the API records and open the inspector; Escape returns focus" | the tool-step "Open ..." button for the rolled-back invocation was visible and focusable immediately | the step's "Open 2 records" control is activated first, then the same button is focused, Enter opens the inspector, Escape returns focus to it | Same user-facing guarantee: the stored rolled-back record is reachable by keyboard from the trail, opens the inspector with its id, and Escape restores focus. Step titles, record counts (`toHaveCount`) and verdict/alignment records are asserted exactly as before. |

Unchanged guarantees (all still asserted, no edits): first 1440x900 and 375x812 viewports show the headline, SUCCESS vs VIOLATION and the OVERCLAIM/Phantom lines (`usability.spec`); every API evidence id stays reachable (`phase2_cinematic.spec`); fixture, LIVE, RECORDED and laboratory-clock labels; axe, contrast, keyboard, reduced motion, theme off.

Page height (scrollHeight px, before -> after):
| View | 1440 | 375 |
|---|---|---|
| first visit | 1032 -> 1007 | 1451 -> 1206 |
| after Run Buggy | 4690 -> 3586 (-23.5%) | 8377 -> 6032 (-28.0%) |
| both + Compare | 10357 -> 8092 (-21.9%) | 20221 -> 15943 (-21.2%) |
| stored repair (verified_git) | 10387 -> 8121 (-21.8%) | 18913 -> 14585 (-22.9%) |
The 25% target is met for 375 after-buggy only. Not met: 1440 after-buggy (23.5%), both+compare (22% / 21%) and stored repair (22% / 23%). The remaining height is the evidence graph, the timeline and, on the compare pages, two full reports plus the comparison section, each of which tests or the video capture require.

Possible reader-visible costs: the 375 graph canvas is small (20rem); mobile timeline rows do not show the id chip.

## Halloween identity pass (icons, microcopy, ambient ghosts)

Scope: frontend only, no layout redesign. Verified through a temporary
Playwright config (backends on 8765 to 8769, main Vite on 5183, arc Vite on
5174, `HAUNTGRAPH_CORS_ORIGINS` set to the 5183 origin).

- **Icons.** Eight statuses draw a semantic icon (`IconKey` in
  `design/states.ts`, drawn by `GlyphSvg`): OVERCLAIM ghost, VIOLATION
  jack-o'-lantern, rolled back rewind spiral, COMMITTED wax seal, VERIFIED
  shield seal, MATCH paired sigils, Recorded fact archive scroll,
  Deterministic finding rune lens. `shape` and `mark` stay on every spec (the
  distinctness tests key on them); the icon only changes the drawing. Glyphs
  stay `aria-hidden` beside their text, so accessible names are unchanged.
- **Microcopy.** Themed progress titles lead only while their stage rule holds
  (`ProgressStage.theme`); the functional name stays visible beneath. "Tracing
  the Exorcism" additionally requires the Git-verified fix fields.
  Before/After side captions come from `sideTheme()` and need VIOLATION plus
  OVERCLAIM (before) or VERIFIED plus MATCH (after).
- **Ghosts.** Four fixed ghosts, only at >= 1280px, in the viewport margins
  outside the 72rem column (none below). Not tied to a verdict.
- **Test changed:** `e2e/phase2_cinematic.spec.ts` keeps its whitelist of idle
  animation names; `hg-ghost-float` was added because the ghosts are a new,
  intended idle animation. Rules unchanged: no rAF, transform-only, the mote
  budget (<= 12) and the reduced-motion zero-animation check still hold.
