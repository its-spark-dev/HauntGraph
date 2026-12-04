# HauntGraph: Devpost submission text (Costume Contest)

> **STATUS: READY FOR OWNER REVIEW (task 20.5 preparation).** Nothing here has been submitted.
> One link is still a placeholder and must be filled by the owner: the public demo URL. The GitHub
> repo URL and the YouTube URL are filled in. See [`docs/submission-readiness.md`](../docs/submission-readiness.md)
> for the checklist and the order of owner actions.
>
> Fill-in markers used in this file:
> `<<PUBLIC_DEMO_URL>>`, `<<OWNER_CONFIRM: ...>>` (the YouTube URL is filled in: https://youtu.be/H2okdHyFuZE).
> Search the file for `<<` before pasting; none may remain.

Rules and criteria this text targets (read 2026-12-04): the
[Kiroween 2026 overview](https://kiroween.devpost.com/) and
[Official Rules](https://kiroween.devpost.com/rules). Content paraphrased from those pages.

---

## Project name

**HauntGraph**

## Category

**Costume Contest** (a haunting, polished, unforgettable user interface that carries spooky design
elements that enhance the app's function). Student bonus: see
[`student-eligibility.md`](./student-eligibility.md) (owner decision).

## Tagline

**Every success leaves a trace. Some are ghosts.**

This line is shown in the app (`frontend/src/investigation/Investigation.tsx`). It was written
around HauntGraph's own "reported success vs verified outcome" idea. Before pasting, the owner
should re-check it against current product listings; no check against live listings has been made.

## Elevator pitch (under 200 characters)

An AI agent says "success". HauntGraph checks what actually happened, shows the gap as a ghost
over the evidence, and proves the fix.

---

## Inspiration

Agents and automated workflows grade their own homework. A tool can return `success` after a write
that was rolled back, or after a transient fault it quietly swallowed. Nothing independent looks,
so the gap between "it said it worked" and "it worked" shows up later, somewhere else. We call that
gap **Phantom Success**. We wanted a tool that lets an engineer see the gap, click every piece of
evidence behind it, and then prove a repair, without trusting the agent's own report.

The Halloween theme fits the idea: a claim that nothing stands behind is a ghost. We made that
literal in the interface, but only where it carries meaning (see Design below).

## What it does

HauntGraph compares a **Reported Success** (what the run says about itself) with a **Verified
Outcome** (what an independent checker finds, judged against a contract declared beforehand).

The core flow (everything below is laboratory fixture data produced by HauntGraph's own Fault Lab,
not a production system; the UI and API label it as such):

1. **Phantom Success.** A buggy agent persists a report. A seeded transient fault rolls the write
   back, the agent does not retry, and it reports `SUCCESS`.
2. **Independent verification.** A separate checker reads the committed store on its own connection
   and finds no committed row. The verdict engine returns **VIOLATION**, and the claim alignment is
   **OVERCLAIM**. The verdict is computed from Observations only; the agent's claim is never an
   input.
3. **Spectral View.** The claim is drawn ghosted over observed reality. **Reveal Reality** walks
   through the mismatch step by step. **Evidence Trail** lists the stored records that back it.
   Every node and record opens by stable id.
4. **Before/After.** The repaired implementation runs under an equivalent setup (same task, contract
   version, inputs and fault configuration; six manifest fields are compared). The result is
   VIOLATION to VERIFIED, and OVERCLAIM to MATCH.
5. **Git-verified repair versus unverified control.** The repair comparison is marked
   `verified_git` only when the server itself confirms that the source changed between two commits
   (before is an ancestor of after, source digests differ and match the files at those commits).
   Two implementations that were already committed, compared with no repository, stay
   `unverified`. A client-supplied label or SHA never upgrades that status.
6. **Honesty rules in the product.** Absence of evidence never produces a VIOLATION: an open window is
   PENDING and an expired window with no decisive record is INCONCLUSIVE. Every finding names the
   Observations and conditions it used; an evidence gap names zero Observations.

There is also a Developer CLI (`hauntgraph evaluate`, `verify-artifact`) and a read-only MCP server
that lets Kiro query real executions, verdicts, findings and fix/retest comparisons.

The demo needs no paid LLM, no API key and no network access.

## How we built it

- **Backend:** Python 3.11, FastAPI, Pydantic v2, SQLite. Packages `models`, `store`, `engine`,
  `faultlab`, `api`, `cli`, `mcp` under `backend/hauntgraph/`.
- **Deterministic Fault Lab.** Scenarios run in isolation with a seeded fault, so the same scenario,
  contract and seed produce the same verdict. A Virtual Clock is the only time source for observation
  windows; logical capture and ingestion markers are separate from a display-only audit time, so a
  real-time run and an accelerated run agree.
- **Append-only evidence.** Each evaluation appends one immutable verdict row and one alignment row
  with a logical evaluation time and sequence cutoff. Nothing is updated or deleted; the current
  verdict is selected by a fixed rule and an earlier "as of" result is never rewritten.
- **Provenance MAC.** Terminal evidence (positive and authoritative-negative Observations) counts only
  if its server-issued tag verifies, its producer is on an authorized list, and its condition
  binding matches the condition under evaluation. A claim cannot author an Observation. The
  fixture flag is derived from the execution and covered by the tag.
- **Git verification guard.** `verified_git` needs a server-confirmed before-to-after relationship
  and different source digests; identical digests short-circuit to `unverified`.
- **Read-only MCP server.** Five tools (`list_executions`, `get_execution_evidence`, `get_verdict`,
  `get_findings`, `get_fix_retest_comparison`). The SQLite file is opened read-only with
  `PRAGMA query_only`. No write tool exists.
- **Frontend:** Vite, React 18, TypeScript, React Flow (`@xyflow/react`), TanStack Query. Design
  tokens live in one source file; colour never carries meaning alone (every state also has a text
  label and a glyph). Reduced motion and `?halloween=off` keep all meaning in text.
- **Tests:** 1180 backend tests pass in a fresh clone (run 2026-12-04 in a throwaway clone of the
  committed `main`), including Hypothesis property tests. The frontend has unit tests and Playwright
  end-to-end specs (`frontend/e2e/`), including an accessibility smoke and the three-minute arc.
  `make test` runs the backend suite plus frontend lint and build.

Full detail: [`README.md`](../README.md), [`docs/demo-arc.md`](../docs/demo-arc.md),
[`docs/visual-identity.md`](../docs/visual-identity.md), [`docs/accessibility.md`](../docs/accessibility.md).

## How Kiro was used

This section answers the rules' request for a write-up on how Kiro was used. Everything here is
backed by files in the repository; where something is unverified, it says so.

**Spec-driven development (the backbone).** The whole project was planned in
`.kiro/specs/hauntgraph-core/`: `requirements.md`, `design.md`, and `tasks.md` (a dependency-ordered
task plan with waves, priorities and completion checks; `tasks.meta.json` holds task metadata).
Reasoning through the spec before coding caught four design defects before any engine code existed
(clock-domain mixing, a fix/retest API that treated "unverified" as an error, verdicts that could be
overwritten, and a "verified fix" label that could be earned by an identical re-run). A programmatic
check of the task graph also caught ordering defects. Each is written up with the fix and the tests
that guard it in [`KIRO_USAGE.md`](../KIRO_USAGE.md) (Parts A and B). Later, implementation found a
real defect in code already written (Stage 1 trusted `observation_type` without checking
provenance); it is recorded in Part B2 together with the fix.

**Steering.** Six files in `.kiro/steering/` encode the rules the build must not break: project
overview and thesis, evidence integrity (a claim never authors an Observation; verdict independent of
claim; absence of evidence is not failure), the clock-domain rule, backend conventions, frontend
conventions, and a canonical glossary. They kept Kiro's output consistent across a long build,
for example in naming the verdict and alignment vocabularies.

**Hooks.** Two hook definitions are committed in `.kiro/hooks/`: backend ruff, black and pytest on
saving a Python file, and frontend lint and format check on saving a TypeScript or CSS file. **Honest
status: the automatic PostFileSave trigger is UNVERIFIED.** We have not observed an auto-triggered hook
run. The one log in `.kiro/hooks/evidence/` is a manual execution of the hook's own command, and says
so in its header. All lint and test runs during development were manual commands, and we do not cite
them as hook activity.

**MCP (a real Kiro IDE interaction).** In Wave 17 the Kiro IDE loaded a workspace MCP config for the
read-only `hauntgraph-evidence` server (the file is local and not tracked; the exact content is in
[`docs/kiro-mcp.md`](../docs/kiro-mcp.md)). The orchestrating Kiro agent called its tools through
Kiro's MCP client to read a real VIOLATION/OVERCLAIM run, a real VERIFIED/MATCH run and the
comparisons. That session found a gap: the MCP process had no Git repository configured, so it
reported a comparison `unverified` where the REST API reported `verified_git`. The fix added a
`--git-repo` option; Kiro then re-read the same comparison and it returned `verified_git`, while the
control comparison stayed `unverified`. This is recorded with ids in `KIRO_USAGE.md` ("Wave 17, Task
17.2"). It is a **recorded** episode; the video and UI label it RECORDED and never as live editing.

**A real Kiro-assisted source repair.** A deliberately buggy implementation
(`backend/hauntgraph/faultlab/impl_kiro_repair_target.py`) was run to record a before-VIOLATION at commit
`833f198`. A Kiro sub-agent edited that one file with normal file editing (inspect the attempt
result, retry up to three times, report failure truthfully). The repair is commit `3f6643e`, a direct
child of `833f198`. A re-run recorded an after-VERIFIED retest, and the comparison came back
`verified_git`. The repair was not done through MCP. `make demo-arc` rebuilds this from the real Git
history, and says that the BEFORE run is historical source re-executed today, not the original run.

**Kiro-orchestrated sub-agent execution.** Individual tasks from `tasks.md` were delegated to Kiro
sub-agents by an orchestrating Kiro agent, one task at a time, with the spec as the contract. `tasks.md`
holds the wave structure, dependencies and completion checks that each delegated task was held to.

**Property-based testing.** Hypothesis property tests cover verdict and alignment rules, the
claim/evidence boundary, manifest equivalence and orchestration
(`backend/tests/test_properties_*.py`). We do not claim that a property test found a specific bug that
unit tests missed; the defects listed above came from spec review and from a decision-table test.

<<OWNER_CONFIRM: state which Kiro surfaces were actually used (IDE; CLI, Web, Crew), whether any
custom agents or Kiro powers were used, and what the owner personally did versus what the Kiro
agents did. The repository only evidences Kiro IDE spec/steering/hooks/MCP and sub-agent task
execution. Delete this marker once answered, or write "not used".>>

## Challenges

- **Never letting a claim become evidence.** The first Stage 1 decision logic trusted an
  observation's type alone. A forged "positive" could have manufactured VERIFIED. Fixing it meant
  adding server-issued provenance, an authorized-producer list and condition binding, and failing
  closed. (`KIRO_USAGE.md` B2.1.)
- **Time.** Mixing logical and wall-clock time would make verdicts depend on machine speed.
  Separating capture time, logical ingestion marker and display-only audit time fixed it.
- **Telling "not proven" from "wrong".** The fix/retest API had to return a normal result with an
  `unverified` status instead of an error.
- **A real repair that can be re-proven.** The Git proof needs the real before and after commits, so a
  shallow clone cannot run `make demo-arc`. We kept that requirement instead of faking the pair.
- **Hosting.** A public deployment is not live (see Limits).

## Accomplishments we are proud of

- A complete Phantom Success story that a judge can run from a clean clone in about a minute of
  setup, and click through to every stored record.
- Verification that is strict in both directions: the system refuses to call a missing record a
  violation, and refuses to call an identical re-run a proven fix.
- A recorded, honest Kiro-assisted repair with the commit pair kept in history, and a comparison page
  that labels what is LIVE, RECORDED, or historical source re-executed today.
- An interface where each visual element is bound to a verification state, with keyboard-only
  navigation, reduced-motion support and automated accessibility checks.

## What we learned

- Writing the glossary and invariants as steering files made later work much more consistent than
  restating rules in each prompt.
- A spec review is cheap compared to rewriting an engine. Four of our worst design mistakes died on paper.
- Being strict about labels (recorded, fixture, unverified) costs little and keeps the story credible.

## What's next

Hosted public demo (the deployment readiness work is written but not executed); a schema change so
that every public response carries a fixture label; Kiro hook auto-trigger verification; importing
real run artifacts beyond the local JSON verifier; more scenarios.

## Prior art, stated plainly

Outcome contracts, deterministic agent verification, evidence citations, timeline inspection and
imported runs already exist in other products, for example StateProof. HauntGraph does not claim to
have invented outcome verification. What it adds is (1) an actual controlled failure execution, (2) an
interactive Spectral investigation of the evidence, (3) reproducible fault injection, (4) an equivalent
before/after comparison, and (5) a real, recorded Kiro-assisted repair and retest.

## Limits and honesty notes (read these)

- **All data is laboratory fixture data** from the Fault Lab (`is_fixture`). Nothing is a production
  observation.
- **The demo video is a recording of the local build.** It is not the application. The comparison pages in
  the video are RECORDED replays; the BEFORE run is historical source re-executed on the recording day.
- **The Kiro IDE investigation and repair are recorded episodes** (2026-11-18), never shown as live editing.
- **No public deployment exists.** `PUBLIC DEPLOYMENT HOLD`: see
  [`deployment-target.md`](./deployment-target.md). Judges use the local test build.
- **GitHub Actions has run on the public repository.** All four jobs (Backend lint + deterministic tests,
  Frontend lint/format/test/build, clean_clone_repro_gate, three_minute_arc_gate) passed on commit
  `8901346` in [run 47412787828](https://github.com/its-spark-dev/HauntGraph/actions/runs/47412787828)
  (backend 1188 tests, frontend 273 unit tests). The backend job passed on a rerun: one MCP
  signal-timing test flaked once on the runner. The docs-only commit `cc089d7` also passed all four jobs in
  [run 47414814387](https://github.com/its-spark-dev/HauntGraph/actions/runs/47414814387).
- **The Kiro PostFileSave hook auto-trigger is UNVERIFIED** (see above).
- Git proof covers one local-only repair target file at one commit pair, and depends on a repository on
  the machine that runs the server.

## Built with

Kiro (IDE, specs, steering, hooks, MCP, sub-agents), Python 3.11, FastAPI, Pydantic v2, SQLite,
python-ulid, Hypothesis, pytest, ruff, black, Vite, React 18, TypeScript, React Flow (`@xyflow/react`),
TanStack Query, Playwright, Vitest, Model Context Protocol (stdio, read-only), GNU make.
No paid LLM or external API is used.

## Links (owner fills before submitting)

| Item | Value |
|---|---|
| Public demo URL | `<<PUBLIC_DEMO_URL>>`: none exists. If still none, enter the repo URL here and use the testing field (below). Never paste the video link as the app link. |
| GitHub repo URL | `https://github.com/its-spark-dev/HauntGraph` (public, main published). |
| YouTube video URL | https://youtu.be/H2okdHyFuZE: must be public, under 3 minutes. |
| Judge testing instructions | paste [`judge-testing.md`](./judge-testing.md) into the Devpost testing field |

## Judging criteria mapping (five equal dimensions)

Criteria wording paraphrased from the [Official Rules](https://kiroween.devpost.com/rules).

| Dimension | Evidence |
|---|---|
| **Potential Impact** (real problem, real audience, useful and accessible) | Engineers running agents and workflows need to know whether a reported success is real. HauntGraph gives an evidence-backed verdict, a developer CLI, a local JSON verifier, and an MCP server so agents' own tooling can read verdicts. Accessibility is tested (`docs/accessibility.md`). |
| **Technological Implementation** (depth and variety of Kiro use, strategy, experimentation) | Spec-driven plan with defects caught in review, six steering files, two hooks (auto-trigger honestly UNVERIFIED), a real Kiro IDE MCP investigation that found and drove a fix, a real Kiro sub-agent repair `833f198 -> 3f6643e` verified in Git, sub-agent task execution, Hypothesis property tests. See `KIRO_USAGE.md`. |
| **Design** (complete, coherent, polished, intentional) | A haunted forensic observatory where each flourish binds to a verification state; Spectral View, Reveal Reality, Evidence Trail, before/after; tokens in one source; WCAG checks; reduced motion; theme-off mode. See `docs/visual-identity.md`. |
| **Innovation/Idea** (novel, differs from existing) | Outcome verification exists elsewhere (stated above). The new combination is controlled failure execution, a spectral claim-over-reality view, seeded fault injection, equivalent before/after comparison, and a Git-verified Kiro repair beside an unverified control. |
| **Presentation** (video shows it working end to end, clear pitch) | Under-three-minute video of the local build following `docs/demo-arc.md` (reported success, contradictory verdict, rolled-back write, Spectral View, inspectable proof, Git-verified repair, VERIFIED retest, MCP retrieval), labeled RECORDED where it is. Video link: https://youtu.be/H2okdHyFuZE. |

## Best Student Project

Owner decision. If entering, fill the fields in [`student-eligibility.md`](./student-eligibility.md)
and select Costume Contest as the student category. All team members must be students.

## Bonus blog and social posts

Optional (tasks 21.5 and 21.6, not started). Per the rules, a blog post must be published on a
third-party platform, mention Kiroween 2026, and be published before the deadline; a social post must
start with `#KiroweenHackathon26`. Neither is needed for core eligibility.
