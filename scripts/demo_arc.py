"""Build the evidence DB for the three-minute demo arc (Task 18.2).

    python scripts/demo_arc.py [--db PATH] [--manifest-out PATH] [--overwrite]

Reproduces the REAL Kiro-assisted repair episode of Wave 17 (KIRO_USAGE.md) from source
history, into a NEW evidence DB (default ``backend/.hauntgraph-local/demo-arc.sqlite3``,
gitignored). It never touches ``backend/.hauntgraph-local/evidence.sqlite3``.

1. BEFORE: a temporary ``git worktree`` at commit 833f198 supplies the historical backend
   code, and the ``kiro_repair_target`` scenario is run with that code
   (``HAUNTGRAPH_GIT_REPO`` = the worktree, so the server itself observes
   ``change_reference`` = 833f198). The worktree is removed afterwards.
2. AFTER: the repaired source (commit 3f6643e, byte-identical at HEAD) runs with the
   checked-out code and the repository root, so ``change_reference`` = HEAD.
3. ``POST /fix-retest`` with ``prove_fix`` and the repository root. The server must return
   ``verified_development_fix`` / ``verified_git``; otherwise this script exits nonzero.
4. Control: the public buggy and corrected implementations, compared without a repository
   (``existing_impls_compared``, ``unverified``).

Needs a clone with full history. Nothing is fabricated: any failed check exits nonzero.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DIR = REPO_ROOT / "backend" / ".hauntgraph-local"
DEFAULT_DB = LOCAL_DIR / "demo-arc.sqlite3"
DEFAULT_MANIFEST = LOCAL_DIR / "demo-arc.json"
PROTECTED_DB = LOCAL_DIR / "evidence.sqlite3"
SOURCE_REL = "backend/hauntgraph/faultlab/impl_kiro_repair_target.py"
BEFORE_COMMIT = "833f198e1758f4c7450656737c97f3ded68bd089"
AFTER_COMMIT = "3f6643e75f505bd89053663625c14a060d4ac5e7"
BEFORE_SHA = "6cd99ddb725e8810de9e6aec6eac822944a2074a17230448c6c4b756f5604c86"
AFTER_SHA = "10065f91b09f4225bf0ac8777f67924680fec95aabf68b7255e0648df1de2124"
RUN_URL = "/scenarios/phantom_success/run"
# The real Wave 17 records (KIRO_USAGE.md). Reference only: they live in the untouched
# backend/.hauntgraph-local/evidence.sqlite3, never copied or re-created here.
WAVE17_REFERENCE = {
    "note": "Recorded real Kiro IDE interaction (KIRO_USAGE.md, Wave 17 / Task 17.2). "
    "These ids are in backend/.hauntgraph-local/evidence.sqlite3, not in the demo-arc DB.",
    "before_execution_id": "exe_01M7QS81NTC7BDAV7M0P400321",
    "after_execution_id": "exe_01M7QSV17SWP2QGVEMBQ5QS9AE",
    "fix_retest_id": "rtt_01M7QSV6SZ9Q7WH621F4M99HDT",
    "control_fix_retest_id": "rtt_01M7QRJEE7N80C57A1C8PKXDTE",
    "before_verdict_id": "vdt_01M7QS81PT7NE83D4Y10JVVRQZ",
    "before_alignment_id": "aln_01M7QS81PT7NE83D4Y10JVVRR0",
    "after_verdict_id": "vdt_01M7QSV191FT96535K5G80KBVT",
    "after_alignment_id": "aln_01M7QSV191FT96535K5G80KBVV",
    "before_commit": BEFORE_COMMIT,
    "after_commit": AFTER_COMMIT,
}


class ArcError(RuntimeError):
    """A check failed; the arc is not built (never papered over)."""


def git(*args: str, cwd: Path = REPO_ROOT) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise ArcError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def verify_history() -> str:
    """Check the source history this arc depends on; return the HEAD commit."""
    if git("rev-parse", "--is-shallow-repository") == "true":
        raise ArcError(
            "this clone is shallow; the demo arc needs full history (git fetch --unshallow)"
        )
    for commit in (BEFORE_COMMIT, AFTER_COMMIT):
        if git("cat-file", "-t", commit) != "commit":
            raise ArcError(f"commit {commit} is missing from this clone")
    if git("rev-parse", f"{AFTER_COMMIT}^") != BEFORE_COMMIT:
        raise ArcError(f"{AFTER_COMMIT[:7]} is not a direct child of {BEFORE_COMMIT[:7]}")
    head = git("rev-parse", "HEAD")
    if subprocess.run(
        ["git", "-C", str(REPO_ROOT), "merge-base", "--is-ancestor", AFTER_COMMIT, "HEAD"],
        check=False,
    ).returncode:
        raise ArcError(f"{AFTER_COMMIT[:7]} is not an ancestor of HEAD")
    for commit, expected in ((BEFORE_COMMIT, BEFORE_SHA), (AFTER_COMMIT, AFTER_SHA)):
        blob = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", f"{commit}:{SOURCE_REL}"],
            capture_output=True,
            check=True,
        ).stdout
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ArcError(f"{SOURCE_REL} at {commit[:7]} does not hash to {expected[:12]}")
    if git("rev-parse", f"HEAD:{SOURCE_REL}") != git("rev-parse", f"{AFTER_COMMIT}:{SOURCE_REL}"):
        raise ArcError(f"{SOURCE_REL} at HEAD differs from {AFTER_COMMIT[:7]}")
    working = hashlib.sha256((REPO_ROOT / SOURCE_REL).read_bytes()).hexdigest()
    if working != AFTER_SHA:
        raise ArcError(f"the working-tree {SOURCE_REL} differs from HEAD (sha256 {working[:12]})")
    return head


def run_child(db: Path, git_repo: Path, pythonpath: Path | None) -> dict[str, Any]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("HAUNTGRAPH_")}
    env.pop("PYTHONPATH", None)
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "demo_arc_run.py"),
            "--db",
            str(db),
            "--git-repo",
            str(git_repo),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO_ROOT,
        check=False,
    )
    if proc.returncode != 0:
        raise ArcError(f"scenario run failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def run_before(db: Path) -> dict[str, Any]:
    """Run the historical source with the historical backend code, then remove the worktree."""
    tmp = Path(tempfile.mkdtemp(prefix="hauntgraph-demo-arc-")).resolve()
    worktree = tmp / "before"
    try:
        git("worktree", "add", "--detach", str(worktree), BEFORE_COMMIT)
        if git("rev-parse", "HEAD", cwd=worktree) != BEFORE_COMMIT:
            raise ArcError("the temporary worktree is not at the BEFORE commit")
        result = run_child(db, worktree, worktree / "backend")
        package = Path(result["hauntgraph_package"])
        if not package.is_relative_to(worktree):
            raise ArcError(f"BEFORE run did not use the worktree code (used {package})")
        return result
    finally:
        subprocess.run(
            ["git", "-C", str(REPO_ROOT), "worktree", "remove", "--force", str(worktree)],
            capture_output=True,
            check=False,
        )
        subprocess.run(
            ["git", "-C", str(REPO_ROOT), "worktree", "prune"], capture_output=True, check=False
        )
        shutil.rmtree(tmp, ignore_errors=True)


def expect(label: str, actual: object, expected: object) -> None:
    if actual != expected:
        raise ArcError(f"{label}: expected {expected!r}, got {actual!r}")


def collect(client: Any, execution_id: str) -> dict[str, Any]:
    """Every stored id of one execution, read back through the REST API."""

    def get(path: str) -> dict[str, Any]:
        resp = client.get(path)
        if resp.status_code != 200:
            raise ArcError(f"GET {path} -> HTTP {resp.status_code}")
        return resp.json()

    detail = get(f"/executions/{execution_id}")
    evidence = get(f"/executions/{execution_id}/evidence")
    verdict = get(f"/executions/{execution_id}/verdict")
    manifest = get(f"/executions/{execution_id}/manifest")
    return {
        "execution_id": execution_id,
        "start_ts": detail.get("start_ts"),
        "end_ts": detail.get("end_ts"),
        "clock_backing": detail.get("clock_backing"),
        "claim_ids": [c["id"] for c in evidence["claims"]],
        "tool_invocations": [
            {"id": t["id"], "attempt_number": t["attempt_number"], "outcome": t["outcome"]}
            for t in evidence["tool_invocations"]
        ],
        "observations": [
            {"id": o["id"], "observation_type": o["observation_type"]}
            for o in evidence["observations"]
        ],
        "finding_ids": [f["id"] for f in evidence["findings"]],
        "verdict_id": verdict["current_verdict"]["id"],
        "verdict": verdict["current_verdict"]["verdict"],
        "alignment_id": verdict["current_alignment"]["id"],
        "alignment": verdict["current_alignment"]["alignment"],
        "manifest_id": manifest.get("id"),
        "implementation_version_label": manifest["implementation_version_label"],
        "source_digest": manifest.get("source_digest"),
        "change_reference": manifest.get("change_reference"),
    }


def build(db: Path, head: str) -> dict[str, Any]:
    from fastapi.testclient import TestClient
    from hauntgraph.api.app import create_app
    from hauntgraph.api.limits import ApiLimits

    timings: dict[str, float] = {}
    t0 = time.monotonic()
    before = run_before(db)
    timings["before_run_s"] = round(time.monotonic() - t0, 2)
    expect("BEFORE verdict", before["verdict"], "VIOLATION")
    expect("BEFORE alignment", before["alignment"], "OVERCLAIM")
    expect("BEFORE source_digest", before["source_digest"], BEFORE_SHA)
    expect("BEFORE change_reference", before["change_reference"], BEFORE_COMMIT)

    t0 = time.monotonic()
    after = run_child(db, REPO_ROOT, None)
    timings["after_run_s"] = round(time.monotonic() - t0, 2)
    package = Path(after["hauntgraph_package"])
    if not package.is_relative_to(REPO_ROOT / "backend"):
        raise ArcError(f"AFTER run did not use the checked-out code (used {package})")
    expect("AFTER verdict", after["verdict"], "VERIFIED")
    expect("AFTER alignment", after["alignment"], "MATCH")
    expect("AFTER source_digest", after["source_digest"], AFTER_SHA)
    expect("AFTER change_reference", after["change_reference"], head)

    # In-process apps; the HEAD code migrates the schema the historical code created.
    os.environ.pop("HAUNTGRAPH_GIT_REPO", None)
    proving = TestClient(
        create_app(db_path=db, git_repo_path=REPO_ROOT, limits=ApiLimits.unlimited())
    )
    before_rec = collect(proving, before["execution_id"])
    after_rec = collect(proving, after["execution_id"])

    t0 = time.monotonic()
    resp = proving.post(
        "/fix-retest",
        json={
            "before_execution_id": before["execution_id"],
            "after_execution_id": after["execution_id"],
            "claimed_change_reference": after_rec["change_reference"],
            "prove_fix": True,
        },
    )
    if resp.status_code != 200:
        raise ArcError(f"POST /fix-retest failed: HTTP {resp.status_code}: {resp.text}")
    repair = resp.json()
    timings["fix_retest_s"] = round(time.monotonic() - t0, 2)
    expect("fix_case", repair["fix_case"], "verified_development_fix")
    expect("fix_evidence_status", repair["fix_evidence_status"], "verified_git")
    expect("git_confirmed", repair["git_confirmed"], True)
    expect("retest_outcome", repair["retest_outcome"], "VERIFIED")
    expect("equivalence_ok", repair["equivalence_ok"], True)
    expect("proof_requested_but_unverified", repair["proof_requested_but_unverified"], False)
    if after_rec["end_ts"] is None or not after_rec["clock_backing"]:
        raise ArcError("the AFTER run did not record end_ts and clock_backing")

    # Honest control: public implementations, no repository, nothing to verify.
    control_client = TestClient(
        create_app(db_path=db, git_repo_path=None, limits=ApiLimits.unlimited())
    )
    control_ids: dict[str, str] = {}
    for key, impl in (("before", "buggy"), ("after", "corrected")):
        r = control_client.post(RUN_URL, json={"impl": impl, "fault": "on", "seed": 1234})
        if r.status_code != 200:
            raise ArcError(f"control {impl} run failed: HTTP {r.status_code}: {r.text}")
        control_ids[key] = r.json()["execution_id"]
    r = control_client.post(
        "/fix-retest",
        json={
            "before_execution_id": control_ids["before"],
            "after_execution_id": control_ids["after"],
        },
    )
    if r.status_code != 200:
        raise ArcError(f"control /fix-retest failed: HTTP {r.status_code}: {r.text}")
    control = r.json()
    expect("control fix_case", control["fix_case"], "existing_impls_compared")
    expect("control fix_evidence_status", control["fix_evidence_status"], "unverified")

    return {
        "schema": "hauntgraph-demo-arc/1",
        "head_commit": head,
        "db": str(db),
        "git_repo": str(REPO_ROOT),
        "source_file": SOURCE_REL,
        "commits": {"before": BEFORE_COMMIT, "repair": AFTER_COMMIT, "after_head": head},
        "digests": {"before": BEFORE_SHA, "after": AFTER_SHA},
        "before": {**before_rec, "code_used": "historical worktree at 833f198 (re-executed today)"},
        "after": {**after_rec, "code_used": "checked-out HEAD"},
        "repair": {
            "fix_retest_id": repair["fix_retest_id"],
            "fix_case": repair["fix_case"],
            "fix_evidence_status": repair["fix_evidence_status"],
            "git_confirmed": repair["git_confirmed"],
            "retest_outcome": repair["retest_outcome"],
            "retest_gate_reason": repair["retest_gate_reason"],
            "equivalence_ok": repair["equivalence_ok"],
            "claimed_change_reference": repair["claimed_change_reference"],
            "reason": repair["reason"],
        },
        "control": {
            "fix_retest_id": control["fix_retest_id"],
            "before_execution_id": control_ids["before"],
            "after_execution_id": control_ids["after"],
            "fix_case": control["fix_case"],
            "fix_evidence_status": control["fix_evidence_status"],
        },
        "timings": timings,
        "wave17_reference": WAVE17_REFERENCE,
    }


def summarize(m: dict[str, Any]) -> None:
    b, a, r, c = m["before"], m["after"], m["repair"], m["control"]
    print("demo arc built")
    print(f"  db:                 {m['db']}")
    print(f"  BEFORE {b['execution_id']}  {b['verdict']}/{b['alignment']}")
    print(f"         source {b['source_digest'][:12]}  commit {b['change_reference'][:7]}")
    print(f"         end_ts={b['end_ts']} clock_backing={b['clock_backing']} ({b['code_used']})")
    print(f"  AFTER  {a['execution_id']}  {a['verdict']}/{a['alignment']}")
    print(f"         source {a['source_digest'][:12]}  commit {a['change_reference'][:7]}")
    print(f"         end_ts={a['end_ts']} clock_backing={a['clock_backing']}")
    print(
        f"  REPAIR {r['fix_retest_id']}  {r['fix_case']} / {r['fix_evidence_status']}"
        f" git_confirmed={r['git_confirmed']} retest={r['retest_outcome']}"
    )
    print(f"  CONTROL {c['fix_retest_id']}  {c['fix_case']} / {c['fix_evidence_status']}")
    print(f"  open: http://localhost:5173/#/compare/{r['fix_retest_id']}")
    print(f"  timings (s): {m['timings']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--manifest-out", type=Path, default=None)
    parser.add_argument("--overwrite", action="store_true", help="replace an existing demo DB")
    args = parser.parse_args(argv)
    db: Path = args.db.resolve()
    out: Path = (args.manifest_out or db.with_suffix(".json")).resolve()
    if args.manifest_out is None and db == DEFAULT_DB.resolve():
        out = DEFAULT_MANIFEST
    if db == PROTECTED_DB.resolve() or db.name == PROTECTED_DB.name:
        print(
            f"demo-arc: refusing to write {db}; it holds the recorded Wave 17 evidence",
            file=sys.stderr,
        )
        return 2
    if db.exists():
        if not args.overwrite:
            print(
                f"demo-arc: {db} already exists; "
                "pass --overwrite (make: OVERWRITE=1) to replace it",
                file=sys.stderr,
            )
            return 2
        for suffix in ("", "-wal", "-shm"):
            Path(str(db) + suffix).unlink(missing_ok=True)
    db.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    try:
        head = verify_history()
        manifest = build(db, head)
    except ArcError as exc:
        for suffix in ("", "-wal", "-shm"):
            Path(str(db) + suffix).unlink(missing_ok=True)
        print(f"demo-arc: FAILED: {exc}", file=sys.stderr)
        return 1
    manifest["timings"]["total_setup_s"] = round(time.monotonic() - started, 2)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    summarize(manifest)
    print(f"  manifest: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
