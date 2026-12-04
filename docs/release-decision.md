# Release decision: publishing local history to the public origin (Task 20.2 support)

> **Historical record.** Written before publication. The repository is now public at
> https://github.com/its-spark-dev/HauntGraph and release
> [v1.0.0](https://github.com/its-spark-dev/HauntGraph/releases/tag/v1.0.0) exists. The status line
> below is the state at the time of writing, not the current state.

Status at time of writing: **DECISION PENDING. Nothing in this document had been executed.**
Written from read-only Git inspection (`log`, `rev-list`, `merge-base`, `grep`, `cat-file`) and
read-only SQLite access (`mode=ro`). No history, config, remote, or database was changed.

## 1. Verified facts

| Fact | Evidence |
|---|---|
| `origin` is `https://github.com/its-spark-dev/HauntGraph.git`, public | `git remote -v` |
| `origin/main` = `e193e8d7b3a9205ef59ea5f1abb5e9c792e16571` ("Initial commit", author `Sang Park <its.spark.dev@gmail.com>`, committer GitHub). It is the merge base with local `main` | `git merge-base origin/main HEAD` |
| Local `main` = `60954a8`, **96 commits ahead** of origin (97 total). `e193e8d` is an ancestor of `cbdc69e`, so a history that keeps `e193e8d` fast-forwards origin | `rev-list --count` |
| **Concern A (metadata).** Four unpushed commits carry author **and** committer `Sanghyeon Park <kimcharming@Sanghyeons-MacBook-Pro.local>` (full name, local username, hostname): `8a00430`, `64ce425`, `49ca079`, `7e20e36` (2026-11-18). Parent of `8a00430` is `79905f8`. The remaining 92 local commits use `its-spark-dev <its.spark.dev@gmail.com>`, including `8f249c4`, `e91d170`, `60954a8` | `git log --format` |
| **Concern B (content).** `.kiro/hooks/evidence/backend-quality-on-save.2026-11-17.log` line 16 is `Repo root:   /Users/kimcharming/...`. Added in `cbdc69e` (only commit touching it) and present in the tree of every one of the 92 commits from `cbdc69e` to HEAD. It is the only blob in any tree matching `kimcharming` or `Sanghyeon` (the hostname is not in any blob, only in A's metadata) | `git log --diff-filter=A`, `git grep` over `rev-list HEAD` |
| The log is genuine Kiro usage evidence, referenced from `KIRO_USAGE.md` line 14 (directory link `.kiro/hooks/evidence/`) | `grep` |
| `cbdc69e` **is an ancestor of both `833f198` and `3f6643e`** (`cbdc69e..HEAD` = 91 commits; `833f198..HEAD` = 21). Any content rewrite of the log changes both repair hashes | `merge-base --is-ancestor` |
| `3f6643e` is an ancestor of `8a00430`, `833f198` is its parent. The repair pair is therefore older than every Concern-A commit | `merge-base --is-ancestor` |
| `.mailmap` is not tracked | `git ls-files` |
| Working tree has uncommitted edits to `.kiro/specs/hauntgraph-core/tasks.md` and `tasks.meta.json`. They are not part of any commit and are unaffected by any option | `git status --short` |

Not a local-only concern: the already-public root commit shows the name `Sang Park` and the
GitHub no-reply committer. No option below touches it.

### Where the repair hashes are hard-coded

Full hashes `833f198e1758f4c7450656737c97f3ded68bd089` (before) and
`3f6643e75f505bd89053663625c14a060d4ac5e7` (after):

- `scripts/demo_arc.py:43-44` (also short forms in the docstring and line 293)
- `scripts/ci/preflight_history.py:20-21` (docstring lines 5-6, PASS message line 57)
- `frontend/e2e/three_minute_arc.spec.ts:270-271` (asserts equality; header comment lines 7-9)
- `docs/demo-arc.md` lines 29-53, 73 (table at 44-45 with full hashes)
- `docs/video/storyboard.md` lines 19, 37-38, 107
- `KIRO_USAGE.md` lines 285-294
- `Makefile:171` and `.github/workflows/ci.yml:89` (short forms in text)
- No Python test files under `backend/tests` hard-code them.

Stored evidence (gitignored, local only; inspected read-only):

| DB | `run_manifest.change_reference` values |
|---|---|
| `backend/.hauntgraph-local/evidence.sqlite3` | `833f198e...` (1), `3f6643e7...` (1), NULL (2) |
| `backend/.hauntgraph-local/demo-arc.sqlite3` | `833f198e...` (1), `dd6158c27f5eb81a2ba17a28d0b56abcb54f9e5b` (1, the arc's HEAD at run time), NULL (2) |
| `backend/.hauntgraph-local/demo-arc.json` | `before_commit`, `after_commit`, `head_commit` = `dd6158c...` |

`dd6158c` is not referenced by tracked files. After any rewrite that includes it, its hash also changes.

## 2. Options

For options 1 and 2 the recorded commit map (old hash -> new hash) is **mandatory**: it is the only
link between published hashes, `KIRO_USAGE.md` narrative, and the old local records. Keep it outside
the rewritten history, for example in a private note and, if the owner wishes, a committed
`docs/commit-map.md` after publication.

### Option 0. Publish as is

- Changes: nothing. Fast-forward push of 96 commits.
- Hashes: none change. Repair `833f198 -> 3f6643e` stays Git-verified; stored DB records still verify.
- Docs/scripts: unchanged and accurate.
- Residual exposure: **A and B both public and permanent** (forks, clones, caches; GitHub keeps
  unreachable objects reachable by hash). Username, full name and hostname become public.
- Reversibility: none in practice. Deleting the repo does not recall copies.

### Option 1. Re-author only the recent unpushed commits (`79905f8..HEAD`)

- Changes: author and committer on `8a00430`, `64ce425`, `49ca079`, `7e20e36` become
  `its-spark-dev`. Content untouched.
- Hashes: **7 commits change** (those four plus descendants `8f249c4`, `e91d170`, `60954a8`).
  Everything up to `79905f8` is identical, including `cbdc69e`, `833f198`, `3f6643e`, `dd6158c`.
  None of the 7 old hashes appear in tracked files.
- Git-verified repair: unaffected. New runs verify; old DB records stay verifiable. `make demo-arc`
  and `preflight_history.py` need no edits.
- Docs/scripts/KIRO_USAGE: no changes. A commit map for the 7 hashes is still advisable.
- Push: still a fast-forward over `e193e8d`.
- Fixes: A. **B remains** (username in a path, line 16, in 92 trees).
- Reversibility: before publication fully reversible if the old tip is kept (a local backup branch
  or the reflog). After publication, not reversible.
- Residual exposure: B only.

### Option 2. Full-history rewrite (A and B)

- Changes: a blob replacement of line 16 (for example `/Users/kimcharming/` -> `/Users/<user>/`) in
  the log plus an author/committer mapping for the four commits, applied with a history-rewriting tool.
- Hashes: `cbdc69e` and **all 91 descendants change**, including `833f198`, `3f6643e`, `dd6158c`.
  Only `e193e8d` and the four commits before `cbdc69e` (`1cf5e2a`, `e465b75`, `63a2aaa`, `204a5e6`)
  keep their hashes, so the push remains a fast-forward over `e193e8d`.
- Git-verified repair: **the repair is preserved structurally** (the before/after parent-child pair
  still exists, same trees apart from the log) but under new hashes.
  - `scripts/demo_arc.py`, `scripts/ci/preflight_history.py`, `frontend/e2e/three_minute_arc.spec.ts`,
    `docs/demo-arc.md`, `docs/video/storyboard.md`, `KIRO_USAGE.md` (and short forms in `Makefile`,
    `ci.yml`) must be updated to the new hashes via the commit map. Until then preflight and the arc E2E
    fail, which is correct.
  - New runs after the update verify normally. Re-run `make demo-arc` to produce fresh Git-verified evidence.
  - Existing local DB records with old `change_reference` values (Wave 17 records in
    `evidence.sqlite3`, arc records in `demo-arc.sqlite3`) will **not** resolve in the rewritten
    repository, so the server will honestly report them unverified. That is correct behaviour. They
    must **not** be edited or re-pointed. They remain a historical record that verifies only against the
    old, private history.
  - The BEFORE/AFTER narrative of "real Kiro repair" is still true, but `KIRO_USAGE.md` should state
    that hashes were remapped by a sanitising rewrite and point to the commit map.
- Fixes: A and B in everything published. The log still exists, but with the path redacted.
  Note the log is then no longer byte-identical to what Kiro produced; disclose this in
  `KIRO_USAGE.md` rather than presenting it as raw output. (Evidence-integrity: redaction is not
  fabrication, but it must be stated.)
- Reversibility: reversible locally if the pre-rewrite tip is kept as a backup ref. Once pushed, the
  rewritten history is the public one. Old objects must never be pushed.
- Residual exposure: none in published history if done before first push. The private backup still holds both.

### Option 3. Separate sanitised repository or squashed snapshot

- Changes: publish a new repo (or one squashed commit) of the current tree with the log redacted.
- Hashes: every hash is new. Single-commit snapshot has no `833f198 -> 3f6643e` ancestry.
- Git-verified repair: **cannot be demonstrated from that repository**. `demo_arc.py`, preflight,
  arc E2E and CI's `three_minute_arc_gate` cannot pass, because they require the two commits. The
  genuine repair could only be claimed as "recorded in a private repository". That weakens the
  Technological Implementation story and conflicts with the integrity rule on repair evidence (no
  fabricated or retroactively invented repair episode). Do not recreate the pair artificially.
- Existing `origin` already holds `e193e8d`; a different history requires a force-push or a new
  repo. Neither is recommended here.
- Reversibility: the private source repo is untouched. Residual exposure: none for the sanitised snapshot.

### Option 4. Keep the repository private; push for CI only

- Changes: set visibility to private (owner action on GitHub) and push history unchanged so CI can run.
- Hashes: none change. Repair verifies; DB records verify.
- Protects: the general public, search indexes and anonymous clones.
- Does not protect: anyone with access (collaborators, GitHub staff, Actions logs, forks made
  while visible). `origin` is **currently public**, so any earlier visibility is already out of
  control. A later public flip exposes the entire history, A and B included. Judges need a public
  repository in the end, so this only defers the decision.
- Reversibility: visibility can be reverted, exposure that already happened cannot.

### `.mailmap` (supplement, not a fix)

A tracked `.mailmap` maps `Sanghyeon Park <kimcharming@Sanghyeons-MacBook-Pro.local>` to
`its-spark-dev` in `git log`, `shortlog` and `blame` output. It changes **display only**. The stored
commit objects keep the real name and hostname, and anyone fetching the history can read them with
`git cat-file` or `--no-mailmap`. It also adds a file that itself names the old identity. It is not a
sufficient control for Concern A.

## 3. Summary

| Option | A | B | Hashes changed | Repair stays Git-verified | Old DB records |
|---|---|---|---|---|---|
| 0 Publish as is | exposed | exposed | none | yes | verify |
| 1 Re-author 7 recent | fixed | exposed | 7 | yes | verify |
| 2 Full rewrite | fixed | fixed (redacted) | 92 | yes, after updating hashes and re-running `make demo-arc` | unverifiable (honest) |
| 3 Separate repo/squash | fixed | fixed | all | **no** | not applicable |
| 4 Private only | not fixed | not fixed | none | yes | verify |

## 4. Recommendation (minimum safe options)

The owner decides. Nothing has been executed.

- Concern A is a real identity leak (full name, username, hostname) and is cheap to fix before first
  push. **Option 1 is the minimum** that removes it with no change to the repair evidence.
- Concern B is a username inside a filesystem path. If the owner judges that acceptable, Option 1
  alone is a safe minimum. If it is not acceptable, **Option 2 is the minimum that removes it from
  published history** and it carries the full hash and evidence consequences above. Option 3 is not
  recommended because it destroys the verifiable repair.
- Option 0 is safe only if the owner explicitly accepts both exposures.
- Option 4 is a valid interim step for running CI, not a resolution.

## 5. Pre-publication checklist

- [ ] Identity fix decided and applied (Option 1 or 2); a backup ref of the old tip kept privately.
- [ ] Hook-log decision recorded: keep unmodified, or redact the path and disclose it in `KIRO_USAGE.md`.
- [ ] Old-to-new commit map saved (mandatory if hashes changed).
- [ ] Re-run the full-history audit over **all** commits (96 unpushed plus root) for author/committer
      identities, hostnames, local paths and secrets.
- [ ] If rewritten: update the hashes in `demo_arc.py`, `preflight_history.py`, `three_minute_arc.spec.ts`,
      `docs/demo-arc.md`, `docs/video/storyboard.md`, `KIRO_USAGE.md` (plus short forms in `Makefile`, `ci.yml`).
- [ ] Re-run `make ci-preflight-history` and `make demo-arc`; keep old local DBs untouched as historical
      evidence and do not claim they verify against the new history.
- [ ] Confirm the push is a fast-forward over `e193e8d`; no force-push to the public branch.
- [ ] Observe a real CI run (clean-clone gate and three-minute-arc gate) on the pushed commit before
      marking 20.2 complete.
