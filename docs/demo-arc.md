# Three-minute demo arc: run of show

The arc tells one evidence-grounded story: an agent reports success, the write was
rolled back, an independent checker sees no committed row, HauntGraph returns
VIOLATION + OVERCLAIM, the code is repaired, an equivalent retest returns
VERIFIED + MATCH, and the server confirms the repair in Git.

Everything runs locally. No network access and no paid LLM are needed.

## Setup (once, about 1 second)

```
make setup            # first time only
make demo-arc         # builds backend/.hauntgraph-local/demo-arc.sqlite3 and demo-arc.json
make demo-arc OVERWRITE=1   # rebuild; refuses to overwrite without OVERWRITE=1
make backend-dev      # in another terminal, with:
                      #   HAUNTGRAPH_EVIDENCE_DB=backend/.hauntgraph-local/demo-arc.sqlite3
                      #   HAUNTGRAPH_GIT_REPO=<repo root>  HAUNTGRAPH_LIMITS=unlimited
make frontend-dev
```

`make demo-arc` needs a clone with full Git history (it checks `git rev-parse
--is-shallow-repository` and the two commits). It never touches
`backend/.hauntgraph-local/evidence.sqlite3`, which holds the recorded Wave 17 evidence.
It prints every id and writes them to `demo-arc.json`.

What `make demo-arc` does:

1. BEFORE: creates a temporary `git worktree` at commit `833f198`, runs the
   `kiro_repair_target` scenario using that commit's own backend code, with the worktree as
   the Git repository, so the server itself observes `change_reference` = `833f198`. The
   worktree is removed afterwards.
2. AFTER: runs the repaired source (commit `3f6643e`, byte-identical at HEAD) with the
   checked-out code. `change_reference` is the HEAD commit.
3. `POST /fix-retest` with `prove_fix`. The script exits nonzero unless the server returns
   `verified_development_fix`, `verified_git`, `git_confirmed` true and retest VERIFIED.
4. Control: the public buggy and corrected implementations are compared with no repository
   (`existing_impls_compared`, `unverified`).

Pinned facts (checked at every build):

| | commit | `impl_kiro_repair_target.py` sha256 |
|---|---|---|
| before | `833f198e1758f4c7450656737c97f3ded68bd089` | `6cd99ddb725e8810de9e6aec6eac822944a2074a17230448c6c4b756f5604c86` |
| repair (direct child) | `3f6643e75f505bd89053663625c14a060d4ac5e7` | `10065f91b09f4225bf0ac8777f67924680fec95aabf68b7255e0648df1de2124` |

## LIVE, RECORDED, and re-executed historical source

| Item | Status |
|---|---|
| The page reads a running backend and the SQLite DB built by `make demo-arc` | LIVE (the app is running) |
| Every report and comparison on `#/compare/<id>` | RECORDED: opened from storage; the badge says RECORDED. Nothing is run by the page |
| BEFORE execution | Historical source (commit `833f198`) RE-EXECUTED today with that commit's code. It is not the original Wave 17 execution |
| AFTER execution | Repaired source re-executed today with HEAD code |
| Kiro IDE investigation through MCP, and the Kiro source edit | RECORDED in Wave 17 (`KIRO_USAGE.md`). Never presented as live editing |
| MCP retrieval step in the e2e test | PROTOCOL test over real stdio JSON-RPC. It is not the Kiro IDE interaction |

The BEFORE run uses older code that did not record an execution end time or clock
backing. The page shows "not recorded" for those; that is accurate, not a defect.

## Run of show (about 3 minutes)

Open `http://localhost:5173/#/compare/<repair.fix_retest_id>` (id in `demo-arc.json`).

| # | Beat | Show | Point at | Seconds |
|---|---|---|---|---|
| 1 | Reported Success | "Before" report: the reported status is SUCCESS and it is labeled self-reported | `before.claim_ids[0]` | 15 |
| 2 | Contradictory Verified Outcome | Verdict VIOLATION beside it; claim and outcome disagree | `before.verdict_id`, `before.alignment_id` (OVERCLAIM) | 20 |
| 3 | The write rolled back | Tool invocation table: attempt 1 Rolled back, no retry. Authoritative-negative observation: the checker found no committed row | `before.tool_invocations[0].id`, the `authoritative_negative` id in `before.observations` | 25 |
| 4 | Spectral investigation | Spectral_View: "Evidence-backed mismatch: OVERCLAIM", the claim ghosted over observed reality; backing records listed by id | the records in the lens | 30 |
| 5 | Inspectable proof | Inspect the finding: its observation and contract condition open with classification labels | `before.finding_ids[0]` | 20 |
| 6 | Fix and retest | Scroll to the comparison: Git-verified development repair, `verified_git`, Git confirmed Yes, all manifest equivalence fields Match | `repair.fix_retest_id` | 30 |
| 7 | Verified outcome | "After" report: VERIFIED + MATCH, attempt 1 Rolled back then attempt 2 Committed. Use Inspect run manifest on both sides to show `change_reference` `833f198...` then HEAD, and the two source digests | `after.verdict_id`, `after.manifest_id` | 25 |
| 8 | MCP retrieval | Show the protocol test output (`npx playwright test e2e/three_minute_arc.spec.ts`) or the recorded Kiro MCP section of `KIRO_USAGE.md` | `get_verdict`, `get_fix_retest_comparison` | 15 |

Also open the control (`control.fix_retest_id`) to show that two pre-existing
implementations stay `unverified`.

The recorded Kiro episode (reference ids, in `evidence.sqlite3` only): before
`exe_01M7QS81NTC7BDAV7M0P400321`, after `exe_01M7QSV17SWP2QGVEMBQ5QS9AE`, comparison
`rtt_01M7QSV6SZ9Q7WH621F4M99HDT`, control `rtt_01M7QRJEE7N80C57A1C8PKXDTE`.

## Verification

```
cd frontend && npx playwright test e2e/three_minute_arc.spec.ts
```

The Playwright config rebuilds the arc into a temporary database, starts a backend with
`HAUNTGRAPH_GIT_REPO` set to the repository root and a second Vite server (port 5174)
that forwards to it. The spec walks beats 1 to 8 in a real browser, then starts
`python -m hauntgraph.mcp --db <demo db> --git-repo <repo>` and speaks JSON-RPC
(2025-06-18, newline-delimited) to check `initialize`, `tools/list`, `get_verdict`
and `get_fix_retest_comparison` against the REST responses. It logs the timings
(`three_minute_arc timings {...}`). The automated walkthrough takes seconds; the
three minutes are for a human narrating it.

## Limitations

- All data is laboratory fixture data (`is_fixture`), not production observations.
- The repair target is a local-only implementation (`impl_kiro_repair_target.py`), not a
  user's real service. Git proof covers that one file at one commit pair.
- The verified Git proof depends on the repository on the machine that runs the server.
  Without `HAUNTGRAPH_GIT_REPO` (or MCP `--git-repo`) the same comparison reads `unverified`.
- GitHub Actions and the Kiro PostFileSave hook auto-trigger are unverified (`KIRO_USAGE.md`);
  every lint and test run in the repair episode was manual.
- The BEFORE run is re-executed history, not the original run, and has no recorded end time.

## Fallbacks

- No network: nothing here uses the network. The Vite and backend servers are local.
- Kiro IDE unavailable: show the MCP protocol test output and the Wave 17 record in
  `KIRO_USAGE.md`, and say which is which.
- Live execution fails or a server will not start: open the RECORDED comparison by id from
  the demo DB (`#/compare/<id>`, or `GET /fix-retest/<id>`), or show the static clean-clone
  `make demo` CLI output.
