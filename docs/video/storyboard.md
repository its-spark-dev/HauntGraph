# Three-minute demo video: storyboard and narration

Target length 2:52 (172 s). A human reading the narration should land between 2:50 and 2:55.
Source: a LOCAL build (`make demo-arc`, `docs/demo-arc.md`), not the hosted deploy. The
narration is written for a human to read aloud; about 2.1 words per second (cap 2.5).

## Honesty rules for every shot

- The video shows a recording of a working local application. Say so once, early ("this is
  the local build running on my laptop"). Never present the video as the application itself.
- Labels used on screen (the capture script draws them in a caption bar; a human editor can
  redraw them):
  - **LIVE APP**: the local application is running and serving this view as a live run. The
    capture does not use it on the compare pages, because they show the "Recorded replay"
    notice ("Nothing is running"); the capture fails if a caption says LIVE beside that notice.
  - **RECORDED**: stored records opened by id (the page says "Recorded replay").
  - **FIXTURE DATA**: laboratory data from the Fault_Lab, not production.
  - **HISTORICAL SOURCE RE-EXECUTED TODAY**: the BEFORE run is the source at commit
    `833f198` run again today with that commit's own code. It is NOT the original Wave 17
    execution. The AFTER run is the repaired source run today.
  - **RECORDED KIRO IDE ACTIVITY** + **NOT LIVE EDITING**: the Kiro investigation and the source repair
    happened on 2026-11-18 (Wave 17, `KIRO_USAGE.md`). The video shows the stored commit diff
    and the written record. Do not narrate it as if Kiro is editing now.
- Do not say the Kiro hook auto-triggered or that GitHub Actions ran; both are unverified.
- Say once that outcome verification already exists in other products (for example
  StateProof); HauntGraph's contribution is the failure execution, the Spectral view,
  repeatable fault injection, equivalent before/after comparison, and a real Kiro repair.

## Ids to point at

Ids of the live arc change each time `make demo-arc` runs. Read them from
`backend/.hauntgraph-local/demo-arc.json` (or the capture's `work-*/demo-arc.json`). The
capture script prints the ids it uses in its caption bar. Fixed facts:

| fact | value |
|---|---|
| before commit | `833f198e1758f4c7450656737c97f3ded68bd089` |
| repair commit (direct child) | `3f6643e75f505bd89053663625c14a060d4ac5e7` |
| before source sha256 | `6cd99ddb...5604c86` |
| after source sha256 | `10065f91...b2124` |
| Wave 17 recorded ids (in `KIRO_USAGE.md`, not in the demo DB) | before `exe_01M7QS81NTC7BDAV7M0P400321`, after `exe_01M7QSV17SWP2QGVEMBQ5QS9AE`, comparison `rtt_01M7QSV6SZ9Q7WH621F4M99HDT` |

Note the beat 6 record shows Wave 17 ids; the app on screen shows today's re-executed ids.
Say "the ids on this screen are from today's re-run; the ones in the record are from the
original session".

Keys in `demo-arc.json`: `before.claim_ids[0]`, `before.tool_invocations[]` (the
`rolled_back` one), `before.observations[]` (the `authoritative_negative` one),
`before.finding_ids[0]`, `before.verdict_id`, `before.alignment_id`, `after.verdict_id`,
`repair.fix_retest_id`, `control.fix_retest_id`.

## Keep off screen

- Terminal prompts or paths containing a username or home directory.
- `.kiro/settings/mcp.json` and any editor tab showing local settings or tokens.
- OS notification popups, menu bar clock and other apps (turn on Do Not Disturb).
- Browser bookmarks, profile names, other tabs, the URL bar if it shows more than
  `localhost`.
- Real credentials of any kind (there are none in the demo; check the shell history too).

## Shots

Page for beat 1 (first 4.5 s) is `http://localhost:<vite port>/#/`. Page for beats 1 (rest) to 5, 7 and 8: `http://localhost:<vite port>/#/compare/<repair.fix_retest_id>`.
Browser at 1920x1080, zoom 100%.

### Beat 1. Introduce Phantom Success (0:00 to 0:20)

- Screen (about 4.5 s): the real landing page of the app, `#/` (wordmark, "YOUR AI SAID
  SUCCESS.", "But did it really?", the "Investigate the Claim" button, the laboratory fixture
  notice). No run is started and nothing is posted; the button is not clicked.
  Labels: LIVE APP, FIXTURE DATA (the landing has no "Recorded replay" notice).
- Screen (rest of the beat): the stored comparison page, framed on the Before report's
  plain-language result sentence ("The agent reported SUCCESS, but an independent check found no
  committed row ..."), not the page top, so the "Before and after" box (which shows the repaired
  result) stays off screen. Then the two cards: "Before: agent reported SUCCESS" beside
  "Before: independently verified VIOLATION".
- Labels: RECORDED, FIXTURE DATA (the page's own notice says "Recorded replay", so no LIVE APP chip).
- Point at: the landing question, then the result sentence and the two cards.
- Narration: "Your AI said success. But did it really? I call a false success Phantom Success. This is HauntGraph, a local build, showing recorded laboratory data. On the left, an agent reports success. On the right, an independent check of the database says the opposite."

### Beat 2. The reported SUCCESS (0:20 to 0:34)

- Screen: scroll so the "agent reported SUCCESS" card is at the top, with its line "Self-report,
  not proof." (the claim is never evidence).
- Labels: RECORDED, SELF-REPORTED CLAIM.
- Point at: `before.claim_ids[0]` (the `clm_` chip) and "Untrusted self-report".
- Narration: "Here is what the agent told us: success. HauntGraph stores that as a claim, not as proof. The agent grades its own work, so its word never decides the result."

### Beat 3. The write really rolled back (0:34 to 1:01)

- Screen: open the "Evidence records" disclosure of the Before report. Show the "Tool
  invocations (agent-side events)" table (the agent's tool call: persist_report, attempt 1, ROLLED
  BACK, no second attempt), then the two independent observations (provisional and
  authoritative negative) below it.
- Labels: RECORDED, HISTORICAL SOURCE RE-EXECUTED TODAY, FIXTURE DATA.
- Point at: the `rolled_back` invocation id and the `authoritative_negative` observation id.
- Narration: "The agent tried to save a report once. The database rolled that write back, and the agent never retried. A separate checker, which the agent cannot influence, looked in the SQLite database and found no committed row. This run is the original buggy source, run again today, so it replays the bug. It is not the first run."

### Beat 4. Independent VIOLATION and OVERCLAIM (1:01 to 1:18)

- Screen: the result summary lines (OVERCLAIM; "Phantom Success: a success report that
  independent verification contradicts"), then the verdict card (VIOLATION) with the OVERCLAIM
  alignment in the Spectral_View header, so verdict and alignment stay distinct.
- Labels: RECORDED, INDEPENDENT VERDICT.
- Point at: `before.verdict_id`, `before.alignment_id`.
- Narration: "The verdict comes only from what the checker saw: VIOLATION. Then we compare it to the claim. The agent said success, the evidence says violation, so the alignment is OVERCLAIM. That is Phantom Success."

### Beat 5. Spectral View (1:18 to 1:37)

- Screen: Spectral_View, "Evidence-backed mismatch: OVERCLAIM", claimed SUCCESS beside
  VIOLATION; press "Reveal Reality" (a real control; five steps appear about 650 ms apart) and
  hold on the five steps; then open "More backing detail" (`spectral-more`)
  and show the stored finding `before.finding_ids[0]` inside it.
- Labels: RECORDED, SPECTRAL VIEW.
- Point at: the claim, the two observations, the finding `before.finding_ids[0]`.
- Narration: "The Spectral View sets the claim beside the observed reality. Reveal Reality walks through it step by step. Every item below is a stored record you can open by id: the observations, the finding, and the condition they support. Nothing here is guessed."

### Beat 6. Recorded Kiro investigation and repair (1:37 to 2:11)

- Screen 0 (about 10 s): the "The recorded repair, step by step" showcase on the stored
  comparison page: steps 1 and 2 are labelled RECORDED, NOT LIVE; step 3 says Git confirms the
  source change.
- Screen 1 (about 12 s): the `git diff 833f198 3f6643e` of
  `backend/hauntgraph/faultlab/impl_kiro_repair_target.py`: the old single call that ignored the
  result (red) against the loop that checks each attempt, retries up to three times, and reports
  failure honestly (green).
- Screen 2 (rest of the beat): the `KIRO_USAGE.md` Wave 17 record.
- Labels: RECORDED KIRO IDE ACTIVITY, NOT LIVE EDITING.
- Point at: `-  # BUG: the tool's outcome (rolled_back) is never inspected.`; `MAX_ATTEMPTS`;
  "The repair was not done through MCP."
- Narration: "Now the part that already happened. During development, Kiro read this evidence through HauntGraph's read-only MCP server, and the code was repaired in one commit. The app labels these steps recorded, not live. This is the recorded diff, not live editing. The old code made one attempt and ignored the result. The repaired code checks each attempt and retries. The write-up in the repository also lists what was not verified, like the automatic save hook."

### Beat 7. Equivalent retest: VERIFIED and MATCH (2:11 to 2:31)

- Screen: the "Before and after" box first, after its resolution animation settles (about 1.5 s;
  Before VIOLATION + OVERCLAIM, attempt 1 rolled back, no retry; After VERIFIED + MATCH, attempt 1
  rolled back, attempt 2 committed). Then open "Manifest
  equivalence, compared executions and retest completion" (`comparison-details`) and end on the
  equivalence table (every field Match); the table is the last frame of the beat.
- Labels: RECORDED, RETEST RE-EXECUTED TODAY, FIXTURE DATA.
- Point at: `after.verdict_id`; the equivalence table.
- Narration: "We ran the repaired code under the same task, contract, inputs and fault. The first attempt still fails, because the fault is still injected, but now the agent retries and the second attempt commits. The checker finds the row. VERIFIED, and the claim matches."

### Beat 8. Server-confirmed repair vs the control (2:31 to 2:52)

- Screen: the comparison header "Git-verified development repair", `verified_git`, "Git
  confirmed Yes"; the showcase step 3 and its note that Git shows the source changed and the
  retest verdict is the behavioural evidence; then the control comparison "unverified" (no
  showcase).
- Labels: RECORDED, SERVER-CHECKED IN GIT, CONTROL: UNVERIFIED.
- Point at: `repair.fix_retest_id` and `control.fix_retest_id`.
- Narration: "Git confirms the source changed, so this is verified_git. The retest verdict is the behavioural evidence. Older implementations never checked in Git stay unverified. Outcome verification already exists elsewhere, for example StateProof. HauntGraph adds the failure run, the Spectral view, repeatable faults, and a recorded Kiro repair."

## Timing summary

| beat | start | length | words | words/s |
|---|---|---|---|---|
| 1 | 0:00 | 20 s | 44 | 2.20 |
| 2 | 0:20 | 14 s | 30 | 2.14 |
| 3 | 0:34 | 27 s | 58 | 2.15 |
| 4 | 1:01 | 17 s | 34 | 2.00 |
| 5 | 1:18 | 19 s | 43 | 2.26 |
| 6 | 1:37 | 34 s | 75 | 2.21 |
| 7 | 2:11 | 20 s | 44 | 2.20 |
| 8 | 2:31 | 21 s | 47 | 2.24 |

Total 172 s (2:52), 375 words, 2.18 words/s overall; no beat is above 2.26 words/s, so each beat keeps a pause for
showing ids. If a human reads slower, trim words rather than speeding up. `docs/video/narration.srt` times each
sentence inside its beat in proportion to its word count (an estimate, not a recording).
