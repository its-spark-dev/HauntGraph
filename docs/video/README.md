# Demo video (Task 19.3)

## STATUS: silent master V4.1 ready (use V4.1); NOT a submission-ready video (no narration yet)

Task 19.3 stays IN PROGRESS until the owner records narration, the final MP4 is muxed, and the
owner has watched it with sound. The video is a recording of the LOCAL build; never present it
as the working application.

### Silent master V4.1 (2026-12-04), use this one for narration
V4.1 is V4 with two corrections; everything else (8 beats, slots 20/14/27/17/19/34/20/21 = 172 s, UI frozen at 57a054a) is unchanged.
1. Beat 8 ending. The final ~8 s now scrolls so the stored After card ("The verified outcome.", VERIFIED, MATCH, attempt chips) sits
   in the upper-middle of the frame (about 300 px from the top). The capture-added end card ("Don't trust the claim. Verify the
   outcome.", tag PRODUCT TAGLINE, caption "End card added by the video...") now sits in the free left page margin (24 to 354 px
   wide, wrapped over three lines, 36 px type; the previous 44 px single-line card did not fit anywhere without covering app
   content at 1920x1080). Capture assertions: the card rect intersects no visible text node and no interactive element of the app
   (checked when the card appears and again at the end of the beat), it lies inside the margin (x < 384), VERIFIED, MATCH and
   "The verified outcome." are fully above the caption bar before and at the end, the unverified control precedes it, and
   PRODUCT TAGLINE appears only with the card.
2. Beat 6 narration (82 words before and after, 2.41 words/s): adds "The automatic save hook was not independently verified.",
   and separates the recorded Kiro commit 3f6643e, the server-checked original source and after-run commit, Git confirmation
   (source changed) and independent verification (the retest shows the repaired behaviour). Old -> new is at the end of
   `docs/video/storyboard.md`; `narration.srt` cues 23 to 31 are re-timed (other cues unchanged, renumbered).
Master and SHA-256: see the table below. Owner steps are the V4 steps with the V4.1 master path. V1 to V4 are retained unchanged.
Not verified: narration, mux, playback with sound, human timing.

| item | where |
|---|---|
| V4.1 master (1920x1080, 30/1, H.264 High, yuv420p, no audio, 172.07 s) | `video-out/2026-12-04-silent-master-v4.1/hauntgraph-demo-silent-master.mp4` (gitignored; with `timings.json` and beat PNGs incl. `beat-8c-end-card`) |
| V4.1 SHA-256 | `5527404fd710f4d87fc4f9a9172b436a3f1d66c5b263fd301957b1beafb19850` |
| V4.1 capture (outside the repo) | `/tmp/hg-video/v41-20261204T130243/` |
Verified for V4.1: beat lengths 20.002, 14.002, 27.000, 17.001, 19.001, 34.002, 20.000, 20.999 s (total 172.07 s); all capture assertions passed; all 242 frames of the last 8 s of beat 8 extracted and compared (control page, scroll, settled After card, card appears, then static); `make video-check` fails only on missing audio.

### Silent master V4 (2026-12-04), fallback
V4 targets the frozen UI at HEAD 57a054a (Evidence Trail, themed Before/After captions, attempt chips, Halloween icons,
ambient margin ghosts, clearer repair showcase step 3). Same 8 beats and 172 s slots. Beat 3 opens on Evidence Trail
steps 2 and 3 (about 11 s, ids closed), then magnifies the app root 1.25x (capture-only, content unchanged, restored
after) on the real ROLLED BACK tool row and the authoritative-negative observation. Beat 6 shows showcase step 3
(before ref 833f198, the server-recorded after ref read from the page, and the repository note naming recorded repair
commit 3f6643e; the caption keeps "repair commit" and "after-run commit" separate), then the real diff with a pinned
header and a scroll to the `run()` loop hunk (asserted in frame), then the KIRO_USAGE.md record. Beat 8 shows verified_git,
the unverified control, then the stored After side (VERIFIED, MATCH) with a capture-added end card "Don't trust the claim.
Verify the outcome." tagged PRODUCT TAGLINE (the card is not app content; it covers part of the Before cards below, not the
badges, which is asserted). The caption check allows PRODUCT TAGLINE only with the card.
| item | where |
|---|---|
| V4 master (1920x1080, 30/1, H.264 High, yuv420p, no audio, 172.07 s) | `video-out/2026-12-04-silent-master-v4/hauntgraph-demo-silent-master.mp4` (gitignored; with `timings.json` and beat PNGs incl. `beat-3b-rollback-record`, `beat-6c-showcase-step3`, `beat-6d-diff-behaviour`, `beat-8c-end-card`) |
| V4 SHA-256 | `dadce0e05865401a8f5f94ecdcca67af23c740386d27e21f5ce6725c125f3697` |
| V4 capture (outside the repo) | `/tmp/hg-video/v4-20261204T051213/` (rehearsal `v4-rehearsal-20261204T051144/`) |
Verified for V4: capture passed all in-frame, caption and end-card assertions; beat lengths 20.001, 14.002, 27.000, 17.001,
19.004, 34.004, 20.003, 21.003 s; `ffprobe` h264 High 1920x1080 30/1 yuv420p, no audio; `make video-check` fails only on the
missing audio stream; frames at start+1 s, middle and end-1 s of every beat plus the final 2 s were opened. Not verified:
narration, mux, playback with sound, human timing.
Narration changes vs V3: beats 3, 6 and 8 only; old -> new is listed at the end of `docs/video/storyboard.md`.
Owner steps for V4: (1) rehearse over the V4 master in QuickTime with the storyboard; (2) record `narration.m4a` in QuickTime;
(3) `make video-mux NARRATION=<file> MASTER=video-out/2026-12-04-silent-master-v4/hauntgraph-demo-silent-master.mp4`;
(4) `make video-check FILE=<output>`; (5) watch end to end with sound; (6) upload to YouTube.
Sync notes (time in the master): 0:00-0:04.5 landing; 0:04.5-0:20 contradiction; 0:20 claim card; 0:34-0:45 trail steps 2
and 3 ("step two ... rolled back", "step three ... no committed row"); 0:45 zoomed tool row, about 0:53 authoritative
observation; 1:01 summary lines, 1:09 verdict card; 1:18 Spectral View, about 1:21 Reveal Reality, finding about 1:30;
1:37 showcase steps 1-2 (about 4 s), about 1:41 step 3 (commits sentence, then the 3f6643e note), 1:52 diff header,
about 1:57 behavioural `run()` hunk (old/new code sentences), 2:05 KIRO_USAGE.md record; 2:11 Before/After with chips,
equivalence table last; 2:31 verified_git, 2:37 control, 2:44 stored After side, about 2:46 end card (tagline last).
V1, V2 and V3 are retained, unchanged (V1 8697b58a...dfdd29, V2 17ad5c32...6fd1, V3 2cad0592...9913).
### Silent master V3 (2026-12-04), fallback
V3 adapts the capture to the frozen cinematic UI (HEAD 109344a). Beat 1 opens for about 4.5 s on the
real landing page `#/` (no run, no POST; captions LIVE APP + FIXTURE DATA, matching the page, which
has only the laboratory fixture notice), then the stored comparison page for the contradiction
(RECORDED + FIXTURE DATA), with no "Before and after" box on screen. Beat 5 presses the real
"Reveal Reality" control and holds on the five steps, then the finding. Beat 6 starts on the
"The recorded repair, step by step" showcase (steps 1 and 2 RECORDED, NOT LIVE; step 3 Git confirms
the source change), then the real 833f198 -> 3f6643e diff, then the KIRO_USAGE.md record. Beat 7 waits
for the resolution animation, shows the attempt chips, and ends on the equivalence table. Beat 8
shows verified_git with the showcase Git step and distinction note, then the unverified control (no
showcase). The caption check now also validates the landing page, and "NOT LIVE" no longer counts as a LIVE claim.
| item | where |
|---|---|
| V3 master (1920x1080, 30/1, H.264 High, yuv420p, no audio, 172.07 s) | `video-out/2026-12-04-silent-master-v3/hauntgraph-demo-silent-master.mp4` (gitignored; with `timings.json` and beat PNGs incl. `beat-1a-landing`, `beat-5b-reveal-steps`, `beat-6a-showcase`) |
| V3 SHA-256 | `2cad05922f31af135f928b1369fc3926eeac745c40847c2253b9cdbd6de29913` |
| V3 capture (outside the repo) | `/tmp/hg-video/v3-20261204T040125/`; sampled frames in `/tmp/hg-video/frames-v3/` |
Verified for V3: capture passed with in-frame assertions and caption checks; beats 20.002, 14.002,
27.001, 17.001, 19.002, 34.001, 20.000, 21.001 s; `ffprobe` h264 High 1920x1080 30/1 yuv420p, no audio;
frames at start+1 s, middle and end-1 s of every beat were opened. Not verified: narration, mux,
playback with sound, human timing.
Narration changes vs the approved script (see `docs/video/storyboard.md`, `narration.srt`): beat 1
opens with "Your AI said success. But did it really? I call a false success Phantom Success."; beat 5
adds "Reveal Reality walks through it step by step."; beat 6 adds "The app labels these steps
recorded, not live."; beat 8 starts "Git confirms the source changed, so this is verified_git. The
retest verdict is the behavioural evidence."
Owner steps for V3: (1) rehearse over the V3 master in QuickTime with the storyboard; (2) record
`narration.m4a` in QuickTime (File > New Audio Recording); (3)
`make video-mux NARRATION=<file> MASTER=video-out/2026-12-04-silent-master-v3/hauntgraph-demo-silent-master.mp4`;
(4) `make video-check FILE=<output>`; (5) watch end to end with sound; (6) upload to YouTube.
Sync notes (time in the master; some scrolls take 1.5 s): 0:00-0:04.5 landing ("Your AI said
success. But did it really?"); 0:04.5-0:20 contradiction (result sentence, then the two cards);
0:20 claim card; 0:34 rolled-back tool call (first ~10 s), then both observations (about 0:44
on); 1:01 summary lines (OVERCLAIM, Phantom Success), 1:09 verdict card; 1:18 Spectral View,
about 1:21 press Reveal Reality, 1:23-1:27 steps appear, finding about 1:30; 1:37 showcase (steps
1-2 for ~5 s, step 3 about 1:43), 1:50 diff, 2:03 KIRO_USAGE.md record; 2:11 Before/After with chips
(settled about 2:14), table scroll about 2:24, equivalence table last frame; 2:31 verified_git, 2:35
showcase Git step and note, 2:41 control unverified.
V1 and V2 are retained, unchanged fallbacks (V1 SHA-256 8697b58a...dfdd29, V2 17ad5c32...e36fd1).
### Silent master V2 (2026-12-01), fallback

V2 fixes the V1 shots so each narrated subject is actually on screen: beat 1 opens on the
plain-language result sentence and never shows the "Before and after" box; beat 3 opens the
Evidence records disclosure (rolled-back tool call, authoritative observation); beat 4 shows the
OVERCLAIM and Phantom Success lines; beat 5 opens "More backing detail" for the finding; beat 7 shows
the "Before and after" box and ends on the equivalence table. The capture now fails if a subject is
hidden or off frame (`assertInFrame`). One narration phrase changed in beat 5 ("sets the claim
beside the observed reality", same word count).

| item | where |
|---|---|
| V2 master (1920x1080, 30 fps, H.264 High, yuv420p, no audio, 172.07 s) | `video-out/2026-12-01-silent-master-v2/hauntgraph-demo-silent-master.mp4` (gitignored; with `timings.json` and beat PNGs) |
| V2 SHA-256 | `17ad5c32f81a9ea21d288a0e4deee3581ce20b40538b3d555b91d29728e36fd1` |
| V2 capture (outside the repo) | `/tmp/hg-video/v2-20261201T083027/` (`frames/` holds 24 sampled frames) |

Verified for V2: the capture passed with the in-frame assertions and caption checks; beat lengths
20.002, 14.001, 27.001, 17.001, 19.002, 34.002, 20.001, 21.001 s (slots unchanged); `ffprobe` shows
h264 High 1920x1080 30/1 yuv420p, no audio; 24 frames (start +1 s, middle, end -1 s of each beat)
were opened and looked at. Not verified: narration, mux, real playback with sound, human timing.
V1 (`video-out/2026-11-19-silent-master/`, SHA-256 below) is retained unchanged. Rebuild with
`MASTER_OUT_DIR=video-out/<new-folder> scripts/video/build_master.sh <capture dir>` (refuses to overwrite).

### What exists (V1 record)

| item | where |
|---|---|
| Shot plan, narration script (357 words, 2.08 words/s), labels, ids, off-screen list | `docs/video/storyboard.md` |
| Subtitle file of the narration, timed to the beats (sentence times are proportional estimates) | `docs/video/narration.srt` (committed) |
| Paced silent capture of beats 1 to 8, 172 s | `frontend/e2e/video/arc_capture.capture.ts`, `frontend/playwright.video.config.ts` |
| Silent master: 1920x1080, 30 fps constant, H.264 High, yuv420p, faststart, no audio, 172.07 s | `video-out/2026-11-19-silent-master/hauntgraph-demo-silent-master.mp4` (gitignored, preserved from `/tmp/hg-video/2026-11-19T05-28-07-498Z/`, which was left in place) |
| `make video-capture`, `make video-master`, `make video-mux NARRATION=<file>`, `make video-check FILE=<mp4>` | `Makefile`, `scripts/video/build_master.sh`, `scripts/video/mux_narration.sh`, `scripts/video/check_final.sh` |

Caption labels follow the page's own notice. The compare pages say "Recorded replay. ... Nothing
is running", so captions there say RECORDED (never LIVE APP). The capture fails automatically if a
caption claims LIVE beside the "Recorded replay" notice, claims RECORDED beside a "Live run"
notice, or if an app page lacks the "Recorded replay" notice. The Kiro beat is labeled RECORDED
KIRO IDE ACTIVITY + NOT LIVE EDITING. The BEFORE run is labeled HISTORICAL SOURCE RE-EXECUTED TODAY.

### What was verified (and how)

- Capture: `make video-capture` passed; beat durations 20.0, 14.0, 27.0, 17.0, 19.0, 34.0, 20.0,
  21.0 s (each within 4 ms of target), total 172.02 s of beats.
- Every beat PNG (1-8, 6b, 8b) was opened and looked at: contradiction visible in beat 1, labels
  legible and consistent with the page, no usernames, hostnames, home paths, tokens or
  notification popups on screen.
- Master: `ffprobe` shows h264 High, 1920x1080, 30/1 fps, yuv420p, no audio stream, 172.07 s.
- Frame sampling only: one frame at the midpoint of each beat extracted from the MP4 with ffmpeg,
  four of them (beats 1, 3, 6, 8) opened and looked at: not black, not corrupt, captions legible.
  `blackdetect` found no black segments. This is frame sampling, NOT real playback review.

### What is NOT verified

- No narration exists. No synthetic voice was used for the deliverable.
- No human-paced timing: nobody has read the narration against the video. The 2.08 words/s
  figure is a calculation, not a measurement.
- No real playback in a player, no audio review, no check on a phone or in a browser.
- Beat 1 is unscrolled for about 7.5 s, then scrolls slightly; the key contradiction stays on screen.
- Upload to YouTube and the public URL.

### Preserved master and integrity

The accepted silent master is kept in the gitignored `video-out/2026-11-19-silent-master/` (with
`timings.json` and the beat PNGs). Confirm it is intact with `shasum -a 256`:

```
8697b58ae13abe8e7711bb6f793cff66b9d6c6e3e2893e33d4b107e9a8dfdd29  hauntgraph-demo-silent-master.mp4
```

### Owner workflow (macOS)

1. **Prep.** Turn on Focus / Do Not Disturb so no notification sounds or banners appear. Put
   headphones on. Use a quiet room.
2. **Rehearse and time.** Open the silent master in QuickTime Player. Read the narration in
   `docs/video/storyboard.md` aloud alongside it, with a stopwatch. Target 2:50 to 2:55 overall and
   each beat inside its slot. Adjust pace, not content.

   | beat | start | slot |
   |---|---|---|
   | 1 | 0:00 | 20 s |
   | 2 | 0:20 | 14 s |
   | 3 | 0:34 | 27 s |
   | 4 | 1:01 | 17 s |
   | 5 | 1:18 | 19 s |
   | 6 | 1:37 | 34 s |
   | 7 | 2:11 | 20 s |
   | 8 | 2:31 | 21 s |

3. **Record.** In QuickTime Player choose File > New Audio Recording, pick your microphone from the
   arrow next to the record button, set Quality to Maximum, press record, start the silent master
   playback in sync (or use a spoken or silent count-in), and read the script. Save with File > Save
   as `narration.m4a`, outside the repo or in `video-out/`. Alternative: Voice Memos, then share or
   export the m4a. Trim leading silence with QuickTime Edit > Trim so the first word lands at 0:00.
   The recording starts when you start talking at the beat 1 start, so trim to that point.
4. **Mux.** `make video-mux NARRATION=/path/to/narration.m4a`. It rejects a missing file, a file
   with no audio stream, names containing `REHEARSAL-TTS`, narration longer than the video, and
   totals above 2:55 plus 1 s. It copies the video stream, encodes AAC 48 kHz stereo 192 kbps (narration shorter
   than the video is padded with silence), writes `video-out/final/hauntgraph-demo-<timestamp>.mp4`
   without overwriting anything, and prints the ffprobe summary and the SHA-256. Override the
   master with `MASTER=<mp4>`.
5. **Validate.** `make video-check FILE=video-out/final/<file>.mp4`. It checks container, faststart,
   H.264 High yuv420p 1920x1080 at constant 30 fps, AAC 48 kHz stereo, duration (warn above 175 s),
   audio length within 1 s of the video, extracts one frame per beat to `video-out/final/<name>-frames/`,
   and prints `volumedetect` and `silencedetect` hints. This is a structural check and a hint, NOT
   a replacement for watching the video with sound.
6. **Review by real playback.** Watch the final MP4 end to end with sound in QuickTime, and once in
   a browser. Checklist:
   - Narration is intelligible.
   - Narration is in sync with each beat.
   - Labels (RECORDED, FIXTURE DATA, HISTORICAL SOURCE RE-EXECUTED TODAY, RECORDED KIRO IDE
     ACTIVITY) are visible and not contradicted by the narration.
   - The contradiction (reported SUCCESS beside VIOLATION) is visible early.
   - No personal information appears.
   - Duration is 3:00 or less.
7. **Report back** the output path, the `make video-check` output and the checklist result so Task
   19.3 can be closed. Then upload to YouTube (unlisted or public, the owner decides) and record
   the URL in `README.md` only after the review (done: https://youtu.be/H2okdHyFuZE).

#### If the narration runs long

Trim words in the over-long beats (the word counts per beat are in `docs/video/storyboard.md`)
rather than rushing. Never speed the video up beyond 1.0x, and never cut the disclosures in beats 6
and 8 (recorded Kiro episode, not live editing; the control stays unverified).

Tooling note: ffmpeg 9.0.2 was installed with Homebrew (`brew install ffmpeg`) because
Playwright's bundled ffmpeg has no H.264 encoder. `brew uninstall ffmpeg` reverses it.

### Run the capture

```
make setup            # first time only (backend venv + npm ci)
cd frontend && npx playwright install chromium   # first time only
make video-capture    # about 3 minutes of capture plus a few seconds of setup
make video-master     # needs ffmpeg; builds a new silent MP4 into video-out/<capture>-silent-master/
```

Output goes to `/tmp/hg-video/<timestamp>/`: `video/*.webm`, `beat-N-*.png`, `timings.json`.
Options: `VIDEO_OUT_DIR`, `VIDEO_BACKEND_PORT` (8791), `VIDEO_VITE_PORT` (5180),
`VIDEO_REDUCED_MOTION=1` (instant scrolling, reduced-motion animation), `VIDEO_SPEED=0.15`
(fast rehearsal only; not a valid capture). Use Node 20 or newer.

### Final review checklist

- [ ] Intelligible narration, in sync with the beats.
- [ ] Total length is 3:00 or less (target 2:50 to 2:55).
- [ ] Narration is audible and clear on speakers and on headphones; no clipping or noise.
- [ ] Beat 1 shows reported SUCCESS beside VIOLATION without scrolling.
- [ ] Every on-screen label (RECORDED, FIXTURE DATA, HISTORICAL SOURCE RE-EXECUTED
      TODAY, RECORDED KIRO IDE ACTIVITY, NOT LIVE EDITING) is readable at 1080p and matches what the narration says.
- [ ] The Kiro section is described as a recorded episode, never as live editing; the hook and
      GitHub Actions are not claimed.
- [ ] The video is described as a recording of the local build, not as the application.
- [ ] The differentiators are stated without claiming outcome verification was invented here;
      prior art is acknowledged.
- [ ] No usernames, home paths, `mcp.json`, tokens, notifications or other personal items appear.
- [ ] The export plays in a browser and on a phone; YouTube processing finishes at 1080p.
- [ ] The YouTube link opens while logged out.
