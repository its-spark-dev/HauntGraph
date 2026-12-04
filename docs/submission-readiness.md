# Submission readiness (Task 20.5, Kiroween 2026)

> **Historical record as of the submission date (2026-12-04).** This is a working document. Its
> `PENDING OWNER` rows were written before publication. Current facts: the repository is public at
> https://github.com/its-spark-dev/HauntGraph; release
> [v1.0.0](https://github.com/its-spark-dev/HauntGraph/releases/tag/v1.0.0) (source release, tag at
> `8901346`); demo video https://youtu.be/H2okdHyFuZE; GitHub Actions passed all four jobs on `8901346`
> and `cc089d7`. There is no hosted deployment. The Devpost draft and eligibility notes were removed
> from the repository.

Prepared 2026-12-04 (about 01:00 PST). **Deadline: Friday 2026-12-04, 2:00 PM Pacific Time.**
Preparation only: nothing has been pushed, deployed, published or submitted. The owner must authorize
and perform every item marked PENDING OWNER.

Status key: **DONE** (evidenced in the repo or by a command run here), **PENDING OWNER** (needs an owner
action or decision), **BLOCKED** (cannot be completed before the deadline, or depends on something that
is not available).

## Official requirements used

Read on 2026-12-04 from the [Kiroween 2026 overview](https://kiroween.devpost.com/) and
[Official Rules](https://kiroween.devpost.com/rules) (both pages returned HTTP 403 to the direct fetch
tool, so they were read through a text-extraction proxy; the owner should skim the live pages once).
Paraphrased:

| Topic | Requirement |
|---|---|
| Deadline | Submission period Oct 30 to **Dec 4, 2026, 2:00 PM PT**. Judging period Dec 16, 2026 to Jan 29, 2027. After the deadline the submission cannot be changed, except limited corrections the organizers may allow (removing infringing material or personal information). |
| New projects only | Must be built during the submission period; any pre-existing code must be disclosed. HauntGraph's first commits are 2026-11-16 and 2026-11-17. |
| Categories | Resurrection, Frankenstein, Skeleton Crew, **Costume Contest** (a polished, haunting UI with spooky design elements that serve the app's function). |
| Working project | A link to a website, functioning demo or **test build**, free of charge until the judging period ends. Judges are not required to test. |
| Repo | Public **GitHub** repo (not GitLab or Bitbucket) with all source, assets and instructions; public and open source with a license file detectable and visible in the About section; must contain `/.kiro` at the root, and `/.kiro` must not be in `.gitignore` (could disqualify). |
| Description | Text description of features and functionality. |
| Video | Under 3 minutes (judges need not watch beyond it); shows the project working on the device it was built for; **public on YouTube**; no third-party trademarks or copyrighted music or material without permission. |
| Kiro write-up | How Kiro was used: IDE/CLI/Web/Crew, custom agents, hooks, spec-driven development, steering, MCP, property-based testing, powers. Insufficient Kiro use can disqualify. |
| Category and bonus | Identify the category and any bonus prizes. |
| Student bonus | All team members are students; per member: LinkedIn, student email, year and degree, school name; proof may be requested. |
| Language | All materials in English. |
| Criteria | Five equal dimensions (20% each): Potential Impact, Technological Implementation, Design, Innovation/Idea, Presentation. |

## Checklist

| # | Item | Status | Evidence or what is missing |
|---|---|---|---|
| 1 | Working app URL **or** local test build with instructions | **DONE** (test build) / **BLOCKED** (public URL) | Local test build instructions in `SUBMISSION/judge-testing.md`, verified in a fresh `/tmp` clone: `make setup`, `make demo` (`RESULT: PASS`), `make demo-arc` (`verified_git`), API and frontend on spare ports, MCP handshake, `make test` (1180 backend tests passed, frontend lint and build passed), `make ci-gates` (4 PASS). No public deployment: `PUBLIC DEPLOYMENT HOLD`, see `docs/deployment-readiness.md`. The Devpost app field gets the GitHub URL, with the test-build instructions in the testing field. |
| 2 | Public GitHub repo | **PENDING OWNER** | Remote `origin` = `https://github.com/its-spark-dev/HauntGraph.git`. *(Historical, written before publication.)* The repository has since been pushed and is public at `https://github.com/its-spark-dev/HauntGraph`; release `v1.0.0` exists. |
| 3 | OSS license, visible in About | **DONE** (file) / **PENDING OWNER** (verify on GitHub) | `LICENSE` is tracked and is the standard MIT text (copyright "Sang Park"). It is also in the already-public root commit, so GitHub should detect it. After the push, open the repo page and confirm the About box shows "MIT license". |
| 4 | `/.kiro` tracked at the root, not ignored | **DONE** | `git ls-files .kiro` lists 14 files: 2 hook definitions and 1 hook log, 5 spec files (`.config.kiro`, `requirements.md`, `design.md`, `tasks.md`, `tasks.meta.json`), and 6 steering files. `git check-ignore .kiro` reports nothing; no `.gitignore` mentions `.kiro`. **`.kiro/settings/mcp.json` is NOT tracked** (`git ls-files .kiro/settings` is empty; it is excluded locally by `.git/info/exclude`, which is not part of the repo, so it cannot disqualify the submission). Caveat: `.kiro/specs/hauntgraph-core/tasks.md` and `tasks.meta.json` have **uncommitted edits** (item 12). |
| 5 | Kiro usage write-up | **DONE** (draft) / **PENDING OWNER** (confirm) | `KIRO_USAGE.md`, `README.md` summary. The repository cannot show which Kiro surfaces (IDE, CLI, Web, Crew), custom agents and powers were used; the owner states that in Devpost. |
| 6 | Demo video: under 3 min, public YouTube | **DONE** (public: https://youtu.be/H2okdHyFuZE) / historical notes follow | Silent master exists (`video-out/`, gitignored, no audio). It still needs owner narration (`docs/video/storyboard.md`, rehearse, record, `make video-mux`, `make video-check`), review with sound, YouTube upload (public, unlisted does not satisfy "publicly visible"), and a logged-out check. Another agent is currently building the video; this document does not cover it further. |
| 7 | Devpost text | **DONE** (draft) / **PENDING OWNER** (paste) | Devpost text was drafted privately and is no longer in the repository. The public video URL is https://youtu.be/H2okdHyFuZE. |
| 8 | Category selected | **PENDING OWNER** | Select **Costume Contest** in the form. Do not select Resurrection, Frankenstein or Skeleton Crew. |
| 9 | Student eligibility fields | **PENDING OWNER** (optional) | Handled privately by the owner in Devpost. Skip the student bonus if any team member is not a student. No personal data is in the repo. |
| 10 | Differentiation and prior art | **DONE** | README and Devpost draft acknowledge existing outcome-verification products (for example StateProof) and list the five differentiators. The tagline is shown in the UI; no check against live listings was made, so the owner should do a quick search. |
| 11 | Hook-log path decision before publication | **PENDING OWNER** | See "Publication decisions" below. |
| 12 | Commit the preparation work | **PENDING OWNER** | Uncommitted now: `README.md`, `SUBMISSION/*`, `docs/submission-readiness.md`, `.kiro/specs/hauntgraph-core/tasks.md`, `tasks.meta.json`, and `frontend/e2e/video/arc_capture.capture.ts` (another agent's video work). The `git status` of a fresh clone is clean, so judges see only committed content. Commit what should be public; the owner decides which. |
| 13 | GitHub Actions observed run | **DONE** | Observed on GitHub: [run 47412787828](https://github.com/its-spark-dev/HauntGraph/actions/runs/47412787828) on `8901346` passed all four jobs (backend 1188 tests, frontend 273 unit tests, `clean_clone_repro_gate`, `three_minute_arc_gate`). Later main commit `cc089d7` (docs-only): [run 47414814387](https://github.com/its-spark-dev/HauntGraph/actions/runs/47414814387) also passed. One MCP signal test flaked once on a runner and passed on rerun. See `docs/ci-and-gates.md`. |
| 14 | Recorded versus live labeling | **DONE** | UI labels RECORDED, FIXTURE DATA, HISTORICAL SOURCE RE-EXECUTED TODAY, RECORDED KIRO IDE ACTIVITY / NOT LIVE EDITING (`docs/demo-arc.md`, `docs/video/storyboard.md`). Devpost text and README state that the video is a recording of the local build and that Kiro episodes are recorded. A known gap: some API responses carry no fixture field (`docs/deployment-readiness.md`, item 10); the UI labels those views. |
| 15 | Hook auto-trigger | **DONE** (honestly disclosed) / **BLOCKED** (cannot be verified) | The PostFileSave auto-trigger has never been observed. All text says UNVERIFIED. Do not claim otherwise. |
| 16 | Dead links or tokens in public text | **PENDING OWNER** | After filling the placeholders, open every link while logged out. |

## Publication decisions (item 11)

Facts from read-only Git inspection on 2026-12-04, updating `docs/release-decision.md` (that file was
written when local `main` was `60954a8`, 96 commits ahead, and is partly out of date):

- Local `main` is `109344a`, 109 commits ahead of `origin/main` (`e193e8d`, "Initial commit", author
  `Sang Park`, already public).
- **Concern A (author identity) appears resolved on `main`:** all 109 local commits show author and
  committer `its-spark-dev <its.spark.dev@gmail.com>`. The old history with the full name, local username
  and hostname is kept on the local branch `backup/before-author-fix` (tip `0d7153f`).
  **Never push that branch.** Push only `main`, by name (`git push origin main`). Never use
  `git push --all`, `--mirror` or `--tags` while that branch exists.
- `git grep` over the current tree finds the local username only in
  `.kiro/hooks/evidence/backend-quality-on-save.2026-11-17.log`, line 16 (`Repo root:
  /Users/<local-username>/...`). Commit `cbdc69e` added it and every later commit contains it (**Concern B**).
- The repair commits `833f198` (before) and `3f6643e` (after, its direct child) are ancestors of `HEAD`
  and unchanged, so `make demo-arc` and `make ci-preflight-history` pass on a fresh clone.

Options for Concern B (the owner decides; none has been executed):

| Option | Effect | Risk before a deadline today |
|---|---|---|
| Publish as is | The username appears in a path inside a public file. Real, unedited Kiro evidence is kept. | None technically. Privacy exposure is permanent once pushed. |
| Rewrite history to redact the path | Changes `cbdc69e` and all 91 descendants, including both repair hashes. Hard-coded hashes in `scripts/demo_arc.py`, `scripts/ci/preflight_history.py`, `frontend/e2e/three_minute_arc.spec.ts`, docs and `KIRO_USAGE.md` would need updating, the video's on-screen hashes would no longer match, and `KIRO_USAGE.md` must disclose the redaction. | **High.** It touches the video, the evidence story and CI, a few hours before the deadline. Not recommended today. |
| Remove or redact only the log in a new commit | The current tree is clean, but history still holds the line, so it does not remove the exposure. It also drops the committed hook artifact the write-up links to. | Low effort, little benefit. |

If the owner accepts a username in a path, publishing as is needs no further edit: the log's own header
already says it is a manual run of the hook's command, and the Devpost draft does not describe it as
hook activity.

## Owner actions, by deadline criticality

Times are estimates. Run from the repository root. Total critical path: about 2.5 to 4 hours, dominated by
video narration and YouTube processing. Start the video and the push in parallel.

| Order | Action | Why it comes here | Est. time |
|---|---|---|---|
| 1 | **Decide Concern B** (item 11) and confirm you accept pushing `main` only. | Blocks the push, and the push blocks the repo URL that everything else needs. | 10 min |
| 2 | **Commit the preparation work** (item 12): review `git status`, add the files you want public (`README.md`, `SUBMISSION/`, `docs/submission-readiness.md`, the `.kiro` task files), commit. | Judges see only committed content. | 10 min |
| 3 | **Push `main` to `origin`** (authorize explicitly; push only `main`, never `backup/*`). Then open the repo page logged out: check the MIT license in About, the `.kiro` folder, and the README. | The repo URL and the license check are required; the Actions run starts here. | 10 min |
| 4 | **Record narration over the silent master**, mux, check, and watch with sound (`docs/video/README.md`, owner workflow steps 1 to 7). Keep it under 3:00; target 2:50 to 2:55. | Longest item. YouTube processing (1080p) adds time after upload. | 60 to 90 min |
| 5 | **Upload to YouTube as Public**, wait for processing, and open the link logged out. Put the URL in `README.md` and the Devpost draft. | Required item; the video link is needed in the form. | 15 to 30 min |
| 6 | **State the Kiro surfaces used in Devpost** (Kiro surfaces, custom agents, powers, who did what). | Kiro write-up is a required item and a scoring dimension. | 10 min |
| 7 | **Fill placeholders** in `judge-testing.md` (YouTube URL, now https://youtu.be/H2okdHyFuZE); `grep -rnE '<<[A-Z_]+' SUBMISSION README.md` must show none. Commit and push that change. | Judges clone from these instructions. | 10 min |
| 8 | **Create the Devpost submission:** paste the text; Costume Contest; GitHub URL in the app field; `judge-testing.md` in the testing field; YouTube URL; repo URL. Save as draft, review as a judge, then submit. | The deadline item. Submit by about **12:00 PM PT** to leave a two-hour buffer. | 30 to 40 min |
| 9 | **Student bonus (optional):** fill per-member fields in the form only if every team member is a student. | Optional. | 10 min |
| 10 | **Quick fresh-clone check of the public repo** (`git clone`, `make setup`, `make demo`, `make demo-arc`) and, after the push, look at the Actions tab. CI runs are observed and green (see item 13). | Confidence only; does not block submitting. | 15 min plus CI time |
| 11 | Optional: bonus blog post or `#KiroweenHackathon26` social post (tasks 21.5, 21.6). Must be published before the deadline to count. | Not required for eligibility. Cut first. | 30 min each |

## Things not to do

- Do not push `backup/before-author-fix`, and do not push with `--all`, `--mirror` or `--tags`.
- Do not describe the video as the working application or the replay as live.
- Do not claim the hook auto-triggered, that GitHub Actions passed, or that a public deployment exists.
- Do not put personal data (student email, LinkedIn, school) in the repository.
- Do not track `.kiro/settings/mcp.json`, and do not add `.kiro` to `.gitignore`.
- Do not edit stored evidence databases or the recorded Wave 17 episode.
