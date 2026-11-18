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
| Central mismatch in first viewport | Desktop and tablet yes. 375px: no, see "not fixed" |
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

- 375px: after pressing Run the contradiction is about one screen below the fold (page-level notice,
  controls and the run header precede it). Left as is; auto-scrolling to a new run would change behaviour.
- Stored comparison pages show the two reports first and the fix-evidence section last, following the
  storyboard order. The fix evidence is not in the first viewport.
- The graph uses React Flow's default curved edges; edge crossings remain. The text alternative lists every edge.
- NOT_ASSESSABLE, PENDING, UNDERCLAIM, superseded/absent observations have no real path in the lab, so they were
  reviewed through unit tests and the specimen page, not real-run screenshots.
- Only Chromium was used. No physical device, no grayscale/colour-blindness simulation beyond the existing tests.
