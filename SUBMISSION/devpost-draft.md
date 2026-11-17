# HauntGraph — Devpost Submission Draft

> **STATUS: DRAFT (task 1.5).** This is the early submission draft. URLs and
> media are placeholders to be filled in before final submission. Do NOT treat
> any placeholder below as a live resource.

---

## Project name

**HauntGraph**

## Tagline

> When an agent says it succeeded, HauntGraph checks whether the outcome
> actually happened.

Tagline-check note: this line was written around HauntGraph's own
"Reported Success vs Verified Outcome" thesis and the Phantom_Success failure
mode. It intentionally does **not** echo existing-product taglines (for
example, it avoids the "<noun>Proof" naming and compressed slogan shape of
products such as StateProof). Re-check this against current listings before
final submission.

## Category

**Costume Contest** (Kiroween 2026).

HauntGraph targets the Costume Contest category. The haunted theme is a
functional verification lens, not decoration: the Spectral_View overlays the
*claimed-but-unverified* state against *independently observed* reality, and
every ghostly element binds to a real verification state.

---

## Thesis: Reported Success vs Verified Outcome

AI agents and automated workflows routinely report `status=success`. That
self-report is a **Reported Success** — a claim about the work. It is not proof
that the declared postcondition actually held.

HauntGraph's single job is to investigate the gap between the Reported Success
(what an Execution claims about itself) and the **Verified Outcome** (what
HauntGraph can independently observe and check against a declared
Outcome_Contract). When an Execution reports success while the declared
postcondition was never established, HauntGraph names that failure mode
**Phantom_Success** and surfaces it as an evidence-backed **OVERCLAIM**.

Guiding principle: *passing an explicit, declared check is evidence that the
declared postcondition held — it is not a claim of arbitrary semantic
correctness.* And: *absence of evidence is not evidence of failure* —
HauntGraph distinguishes an independently verified contradiction (a VIOLATION)
from an undecided state caused by missing or conflicting evidence (PENDING or
INCONCLUSIVE).

---

## The problem, who it's for, and why it matters

**The problem.** Agents and automated pipelines self-report success. A tool can
return `success` after a write that was rolled back, after a transient fault it
silently swallowed, or after a step whose real postcondition was never
established. Downstream systems and humans trust that self-report because
nothing independently checks it. The gap between "it said it worked" and "it
actually worked" is invisible until something breaks later.

**Who it's for.** Engineers who run AI agents or automated workflows and need to
know whether a reported success is real: platform and backend engineers,
developer-tooling teams, and anyone integrating tool-calling agents who wants an
independent, evidence-backed verdict rather than a self-report.

**Why it matters.** As more work is delegated to agents that grade their own
homework, unverified self-reports accumulate silent failures. HauntGraph makes
the claim-vs-outcome gap explicit, evidence-backed, and inspectable, so a
Phantom_Success is caught at the moment it happens instead of discovered
downstream.

---

## Three-minute demo arc

1. **False Success** — The Phantom_Success Scenario runs its buggy
   implementation and reports `status=success`.
2. **Independent Verification** — An independent checker reads the committed
   SQLite report store on its own connection and finds the expected record
   absent.
3. **Spectral Investigation** — The Investigation_Interface's Spectral_View
   reveals the OVERCLAIM: the claimed state ghosted over the observed reality;
   the mismatch glows and is labeled.
4. **Evidence** — Every node and edge in the graph resolves to a stored
   Observation, Execution_Claim, Contract_Condition, ToolInvocation, or
   Verification_Finding — each addressable by a stable id.
5. **Fix** — The corrected implementation (bounded retry + independent
   persistence verification) is applied with a recorded source-change
   reference.
6. **Retest** — The same Scenario, contract version, inputs, and fault
   configuration run again under reset, isolated state.
7. **Verified Outcome** — The before/after comparison shows VIOLATION →
   VERIFIED, with both evidence sets referencing their Observations and
   Contract_Condition evaluations.

---

## Five-dimension narrative stubs (Kiroween 2026, 20% each)

The five official dimensions are equally weighted. Fill each stub with concrete
evidence links before final submission.

### Potential Impact
<!-- TODO: who benefits, how broadly, why the claim-vs-outcome gap matters at
scale. Tie to the problem statement above. -->

### Technological Implementation (effective, authentic Kiro usage)
<!-- TODO: deterministic verdict engine, evidence store, isolated fault lab,
dual-clock model, append-only verdict history. Link KIRO_USAGE.md (task 1.4)
and the four pre-implementation corrections caught via spec-driven development.
Link the read-only MCP integration. -->

### Design
<!-- TODO: Halloween visual design system as a verification instrument;
metaphor -> verification-state bindings; Spectral_View; reduced-motion plan. -->

### Innovation / Idea
<!-- TODO: Phantom_Success / OVERCLAIM framing; Reported Success vs Verified
Outcome; evidence-backed verdicts vs self-reports. -->

### Presentation
<!-- TODO: the three-minute demo arc above, the walkthrough video, and the
hosted live demo. -->

---

## Submission links (PLACEHOLDERS — fill before submitting)

- **Public demo URL:** `TODO_PUBLIC_DEMO_URL` <!-- not yet provisioned; see SUBMISSION/deployment-target.md -->
- **GitHub repo URL:** `TODO_GITHUB_REPO_URL`
- **YouTube video URL:** `TODO_YOUTUBE_VIDEO_URL`
- **Judge testing instructions:** see [`SUBMISSION/judge-testing.md`](./judge-testing.md) (URLs there are also placeholders for now)

---

## Best Student Project eligibility

HauntGraph may also be entered for Best Student Project eligibility. The
required fields are stubbed as clearly-marked TODO placeholders in
[`SUBMISSION/student-eligibility.md`](./student-eligibility.md). No personal data
has been entered yet.

---

## Note on optional bonus submissions

Bonus **blog** and **social** submissions are **OPTIONAL** and are tracked as
separate tasks (**21.5** and **21.6**). They are not part of task 1.5 and are
not required for a competition-ready submission.
