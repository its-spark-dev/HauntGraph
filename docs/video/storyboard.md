# Three-minute demo video: storyboard and narration

Target length 3:00 (a human reading the narration should land between 2:50 and 3:00).
Source: a LOCAL build (`make demo-arc`, `docs/demo-arc.md`), not the hosted deploy. The
narration is written for a human to read aloud; roughly 2.3 words per second.

## Honesty rules for every shot

- The video shows a recording of a working local application. Say so once, early ("this is
  the local build running on my laptop"). Never present the video as the application itself.
- Labels used on screen (the capture script draws them in a caption bar; a human editor can
  redraw them):
  - **LIVE APP**: the page is served by a running local backend and reads real SQLite data.
  - **RECORDED RUN**: the report on screen was opened from storage by id (the page itself
    says "Recorded replay"). Nothing is run by the page.
  - **FIXTURE DATA**: laboratory data from the Fault_Lab, not production.
  - **HISTORICAL SOURCE RE-EXECUTED TODAY**: the BEFORE run is the source at commit
    `833f198` run again today with that commit's own code. It is NOT the original Wave 17
    execution. The AFTER run is the repaired source run today.
  - **RECORDED** + **NOT LIVE EDITING**: the Kiro investigation and the source repair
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

Page for beats 1 to 5, 7 and 8: `http://localhost:<vite port>/#/compare/<repair.fix_retest_id>`.
Browser at 1920x1080, zoom 100%.

### Beat 1. Introduce Phantom Success (0:00 to 0:20)

- Screen: compare page top. Left card "Before: agent reported SUCCESS", right card
  "Before: independently verified VIOLATION". The contradiction is visible at once.
- Labels: LIVE APP, RECORDED RUN, FIXTURE DATA.
- Point at: the two top cards.
- Narration: "AI agents often say a task worked when it did not. I call that Phantom Success.
  This is HauntGraph, running on my laptop. On the left, an agent reports success. On the
  right, an independent check of the database says the opposite. Everything you see is
  laboratory test data."

### Beat 2. The reported SUCCESS (0:20 to 0:40)

- Screen: scroll so the "agent reported SUCCESS" card is at the top.
- Labels: RECORDED, SELF-REPORTED CLAIM.
- Point at: `before.claim_ids[0]` (the `clm_` chip) and "Untrusted self-report".
- Narration: "Here is what the agent told us: success. HauntGraph stores that as a claim, not as
  proof. The agent grades its own work, so its word never decides the result."

### Beat 3. The write really rolled back (0:40 to 1:05)

- Screen: "Tool invocations" table (attempt 1, ROLLED BACK, no second attempt), then the
  two independent observations (provisional and authoritative negative).
- Labels: RECORDED, HISTORICAL SOURCE RE-EXECUTED TODAY, FIXTURE DATA.
- Point at: the `rolled_back` invocation id and the `authoritative_negative` observation id.
- Narration: "The agent tried to save a report once. The database rolled that write back, and
  the agent never retried. A separate checker, which the agent cannot influence, looked in
  the SQLite database and found no committed row. This run is the original source code, run
  again today, so it is a faithful replay of the bug, not the first run."

### Beat 4. Independent VIOLATION and OVERCLAIM (1:05 to 1:25)

- Screen: the verdict card (VIOLATION) and the alignment OVERCLAIM (header of the
  Spectral_View).
- Labels: RECORDED, INDEPENDENT VERDICT.
- Point at: `before.verdict_id`, `before.alignment_id`.
- Narration: "The verdict comes only from what the checker saw: VIOLATION. Then we compare it
  to the claim. The agent said success, the evidence says violation, so the alignment is
  OVERCLAIM. That is Phantom Success."

### Beat 5. Spectral View (1:25 to 1:50)

- Screen: Spectral_View, "Evidence-backed mismatch: OVERCLAIM", claimed SUCCESS beside
  VIOLATION, then "Stored records backing this mismatch" and the finding.
- Labels: RECORDED, SPECTRAL VIEW.
- Point at: the claim, the two observations, the finding `before.finding_ids[0]`.
- Narration: "The Spectral View puts the claim over the observed reality. Every item below is
  a stored record you can open by id: the observations, the finding, and the condition they
  support. Nothing here is guessed."

### Beat 6. Recorded Kiro investigation and repair (1:50 to 2:25)

- Screen 1 (about 20 s): the `git diff 833f198 3f6643e` of
  `backend/hauntgraph/faultlab/impl_kiro_repair_target.py`: the old single call that ignored the
  result (red) against the loop that checks each attempt, retries up to three times, and reports
  failure honestly (green).
- Screen 2 (about 15 s): the `KIRO_USAGE.md` Wave 17 record.
- Labels: RECORDED, NOT LIVE EDITING.
- Point at: `-  # BUG: the tool's outcome (rolled_back) is never inspected.`; `MAX_ATTEMPTS`;
  "The repair was not done through MCP."
- Narration: "Now the part that already happened. During development, Kiro read this evidence
  through HauntGraph's read-only MCP server, and the code was repaired in one commit. This
  is the recorded diff, not live editing. The old code made one attempt and ignored the
  result. The repaired code checks each attempt and retries. The write-up of that session is
  in the repository, including what was not verified, like the automatic save hook."

### Beat 7. Equivalent retest: VERIFIED and MATCH (2:25 to 2:45)

- Screen: "After" report (VERIFIED, MATCH, attempt 1 rolled back, attempt 2 committed) and the
  equivalence table (every field Match).
- Labels: RECORDED, RETEST RE-EXECUTED TODAY, FIXTURE DATA.
- Point at: `after.verdict_id`; the equivalence table.
- Narration: "We ran the repaired code under the same task, contract, inputs and fault. The
  first attempt still fails, because the fault is still injected, but this time the agent
  retries and the second attempt commits. The checker finds the row. VERIFIED, and the
  claim matches."

### Beat 8. Server-confirmed repair vs the control (2:45 to 3:00)

- Screen: the comparison header "Git-verified development repair", `verified_git`, "Git
  confirmed Yes"; then the control comparison "unverified".
- Labels: RECORDED, SERVER-CHECKED IN GIT, CONTROL: UNVERIFIED.
- Point at: `repair.fix_retest_id` and `control.fix_retest_id`.
- Narration: "The server confirmed in Git that the source changed between those two commits,
  so this is marked verified_git. As a control, two older implementations that were never
  checked in Git stay marked unverified. HauntGraph only claims what it can show."

## Timing summary

| beat | start | length |
|---|---|---|
| 1 | 0:00 | 20 s |
| 2 | 0:20 | 20 s |
| 3 | 0:40 | 25 s |
| 4 | 1:05 | 20 s |
| 5 | 1:25 | 25 s |
| 6 | 1:50 | 35 s |
| 7 | 2:25 | 20 s |
| 8 | 2:45 | 15 s |

The narration scripts total 363 words (49, 30, 60, 34, 35, 70, 45, 40 per beat). At 2.3
words per second that is about 2:38, so each beat has a little room for pauses. Beats 1, 3
and 8 are within a second or two of their slot; if a human reads slower, trim words rather
than speeding up. Beats 2 and 5 have spare time for showing ids.
