# Demo video (Task 19.3)

## STATUS: silent master ready; NOT a submission-ready video (no narration yet)

Task 19.3 stays IN PROGRESS until the owner records narration, the final MP4 is muxed, and the
owner has watched it with sound. The video is a recording of the LOCAL build; never present it
as the working application.

### What exists

| item | where |
|---|---|
| Shot plan, narration script (357 words, 2.08 words/s), labels, ids, off-screen list | `docs/video/storyboard.md` |
| Subtitle file of the narration, timed to the beats (sentence times are proportional estimates) | `docs/video/narration.srt` (committed) |
| Paced silent capture of beats 1 to 8, 172 s | `frontend/e2e/video/arc_capture.capture.ts`, `frontend/playwright.video.config.ts` |
| Silent master: 1920x1080, 30 fps constant, H.264 High, yuv420p, faststart, no audio, 172.07 s | `/tmp/hg-video/<timestamp>/hauntgraph-demo-silent-master.mp4` (latest: `/tmp/hg-video/2026-11-19T05-28-07-498Z/`; outside the repo, not committed) |
| `make video-capture`, `make video-master`, `make video-mux NARRATION=<file>` | `Makefile`, `scripts/video/build_master.sh`, `scripts/video/mux_narration.sh` |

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

### Remaining owner steps

1. Read the narration in `docs/video/storyboard.md` aloud while watching the silent master and
   time yourself (target 2:50 to 2:55; trim words rather than rushing).
2. Record the narration (QuickTime Player, File > New Audio Recording, or similar) to a file.
3. `make video-mux NARRATION=<your audio file>`. It checks the audio exists and fits the video
   (total at most 2:55 plus 1 s), copies the video stream without re-encoding, encodes AAC
   48 kHz stereo 192 kbps, and prints codec, resolution, fps, duration and audio presence. Output:
   `hauntgraph-demo-final.mp4` next to the master.
4. Watch the final MP4 end to end with sound in QuickTime and tick the checklist below.
5. Upload (public or unlisted as the contest requires) and add the URL to the Devpost submission
   (Task 20.5).

Tooling note: ffmpeg 9.0.2 was installed with Homebrew (`brew install ffmpeg`) because
Playwright's bundled ffmpeg has no H.264 encoder. `brew uninstall ffmpeg` reverses it.

### Run the capture

```
make setup            # first time only (backend venv + npm ci)
cd frontend && npx playwright install chromium   # first time only
make video-capture    # about 3 minutes of capture plus a few seconds of setup
make video-master     # needs ffmpeg; builds the silent MP4 from the latest capture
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
