# Demo video (Task 19.3)

## STATUS: NOT a submission-ready video

A finished, narrated, YouTube-ready video does not exist yet. What exists is the plan and a
silent screen-capture draft that a human can narrate over. The video is a recording of the
LOCAL build; it must never be presented as the working application.

### What exists

| item | where |
|---|---|
| Shot plan with timecodes, narration script, on-screen labels, ids and off-screen list | `docs/video/storyboard.md` |
| Paced, silent capture of beats 1 to 8 against the real local stack | `frontend/e2e/video/arc_capture.capture.ts`, `frontend/playwright.video.config.ts` |
| `make video-capture` | `Makefile` (last target) |
| Per-beat PNG stills, `timings.json`, the `.webm` | `/tmp/hg-video/<timestamp>/` (outside the repo, not committed) |

The capture draft is a silent 1920x1080 WebM (VP9, 25 fps) of about 3:01, produced by
Playwright. It has no audio and no editing. The stack is the same as the local three-minute
arc: a backend with `HAUNTGRAPH_GIT_REPO` over a demo-arc database built into a temporary
directory (never `backend/.hauntgraph-local/`). `e2e/three_minute_arc.spec.ts` passes on the
same build (9 of 9). The capture file is named `*.capture.ts` so the default `npx playwright test`
never picks it up.

The caption bar drawn at the bottom of the capture is injected by the capture script
(LIVE APP / RECORDED / FIXTURE DATA / HISTORICAL SOURCE RE-EXECUTED TODAY / NOT LIVE EDITING).
No application feature was added for it. Beat 6 is a static page built from the real
`git diff 833f198 3f6643e` and excerpts of `KIRO_USAGE.md`; it shows a recorded episode, not
live editing.

### What is missing

- Narration audio. No human narrator was available, and no synthetic voice was generated.
- A human-timed walkthrough. The capture's holds follow the storyboard's timecodes; nobody has
  read the narration against it to confirm it fits.
- Editing and export to MP4 H.264 1080p 30 fps (the draft is WebM VP9 at 25 fps; ffmpeg is not
  installed on the build machine).
- A human watching and listening to the result. The draft was checked only through
  still images (see below); the video itself was not watched.
- Upload to YouTube and the public URL for the submission.

### Run the capture

```
make setup            # first time only (backend venv + npm ci)
cd frontend && npx playwright install chromium   # first time only
make video-capture    # about 3 minutes of capture plus a few seconds of setup
```

Output goes to `/tmp/hg-video/<timestamp>/`: `video/*.webm`, `beat-N-*.png`, `timings.json`.
Options: `VIDEO_OUT_DIR`, `VIDEO_BACKEND_PORT` (8791), `VIDEO_VITE_PORT` (5180),
`VIDEO_REDUCED_MOTION=1` (instant scrolling, reduced-motion animation), `VIDEO_SPEED=0.15`
(fast rehearsal only; not a valid capture). Use Node 20 or newer.

### Remaining human steps

1. Read `docs/video/storyboard.md`. Turn on Do Not Disturb, close other apps and tabs, and make
   sure no terminal with a home path, `.kiro/settings/mcp.json` or a token is visible.
2. Run `make demo-arc` and the dev servers (`docs/demo-arc.md`), or use the capture as the
   screen track. If recording yourself, perform the walkthrough while reading the narration.
   Time it to 2:50 to 3:00. Trim narration words rather than rushing.
3. Record the narration (QuickTime or OBS, a quiet room, a decent microphone), either live over
   the screen recording or as a separate track to align in an editor.
4. Edit and export MP4 H.264, 1920x1080, 30 fps, AAC audio, under 3:00 (check the contest's
   length limit). Keep the on-screen labels from the storyboard.
5. Watch and listen to the whole export (checklist below).
6. Upload to YouTube (public or unlisted as the contest requires), and add the URL to the
   Devpost submission (Task 20.5).

### Final review checklist

- [ ] Total length is 3:00 or less.
- [ ] Narration is audible and clear on speakers and on headphones; no clipping or noise.
- [ ] Beat 1 shows reported SUCCESS beside VIOLATION without scrolling.
- [ ] Every on-screen label (LIVE APP, RECORDED, FIXTURE DATA, HISTORICAL SOURCE RE-EXECUTED
      TODAY, NOT LIVE EDITING) is readable at 1080p and matches what the narration says.
- [ ] The Kiro section is described as a recorded episode, never as live editing; the hook and
      GitHub Actions are not claimed.
- [ ] The video is described as a recording of the local build, not as the application.
- [ ] The differentiators are stated without claiming outcome verification was invented here;
      prior art is acknowledged.
- [ ] No usernames, home paths, `mcp.json`, tokens, notifications or other personal items appear.
- [ ] The export plays in a browser and on a phone; YouTube processing finishes at 1080p.
- [ ] The YouTube link opens while logged out.

### What was checked for the capture draft

- Captured once in full via `make video-capture` (and once earlier at the same pace before a
  small fix): per-beat durations equal the storyboard slots to within 3 ms, total about
  180.4 s, video about 3:01.4.
- Every beat PNG at 1920x1080 was opened and looked at: the contradiction is visible in beat 1,
  labels are legible, no home paths, usernames or tokens are visible, and nothing overlaps
  the caption bar. Stills are only samples; the moving video was not watched.
- Not checked: audio (there is none), playback of the WebM, the reduced-motion capture path.
