"""Seed ONE real, stored, Git-verified Fix/Retest comparison for the E2E suite.

Run by playwright.config.ts before the main E2E backend starts:

    python seed_git_verified.py <evidence.db> <git_repo_dir> <out.json>

Nothing here is mocked or hand-written into the database. It uses the same code
paths as the product:

1. creates a throwaway Git repository containing the buggy implementation file at
   its repo-relative path, commits it, and runs the buggy scenario through the REST
   API with that repository configured (the manifest records that commit);
2. adds the corrected implementation file, commits it, and runs the corrected
   scenario (the manifest records the second commit);
3. POSTs /fix-retest. The server resolves both commits, checks that the first is an
   ancestor of the second, that the trees differ, and that each implementation file
   at each commit hashes to the manifest's source digest. Only then does it store
   ``verified_git``.

The comparison id and execution ids are written to <out.json>. The script exits
non-zero (so the E2E backend does not start) if the server did NOT verify the fix.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from hauntgraph.api.app import create_app
from hauntgraph.api.limits import ApiLimits
from hauntgraph.faultlab import phantom_success as ps

SCENARIO_URL = "/scenarios/phantom_success/run"
LABELS = {"buggy": "buggy-v1", "corrected": "corrected-v1"}


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def commit_source(repo: Path, implementation: str, message: str) -> str:
    rel = ps.repo_relative_source_path(LABELS[implementation])
    assert rel is not None
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ps.implementation_source_path(implementation), target)
    git(repo, "add", rel)
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def main(db: str, repo_dir: str, out: str) -> None:
    repo = Path(repo_dir)
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    for key, value in (
        ("user.email", "e2e@example.com"),
        ("user.name", "e2e"),
        ("commit.gpgsign", "false"),
    ):
        git(repo, "config", key, value)

    client = TestClient(
        create_app(db_path=db, git_repo_path=repo, limits=ApiLimits.unlimited())
    )

    def run(impl: str) -> dict:
        resp = client.post(SCENARIO_URL, json={"impl": impl, "fault": "on", "seed": 1234})
        assert resp.status_code == 200, resp.text
        return resp.json()

    before_commit = commit_source(repo, "buggy", "e2e: buggy implementation")
    before = run("buggy")
    after_commit = commit_source(repo, "corrected", "e2e: corrected implementation")
    after = run("corrected")

    resp = client.post(
        "/fix-retest",
        json={
            "before_execution_id": before["execution_id"],
            "after_execution_id": after["execution_id"],
            "claimed_change_reference": after_commit,
            "prove_fix": True,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    if body["fix_evidence_status"] != "verified_git" or not body["git_confirmed"]:
        raise SystemExit(f"server did not verify the seeded fix: {body['reason']}")
    Path(out).write_text(
        json.dumps(
            {
                "fix_retest_id": body["fix_retest_id"],
                "before_execution_id": before["execution_id"],
                "after_execution_id": after["execution_id"],
                "before_commit": before_commit,
                "after_commit": after_commit,
            }
        )
    )


if __name__ == "__main__":
    main(*sys.argv[1:4])
