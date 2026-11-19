#!/usr/bin/env python3
"""Preflight: the clone has the full Git history that ``make demo-arc`` and the three-minute
arc E2E need (stdlib only).

``scripts/demo_arc.py`` rebuilds the real Kiro repair episode from commits 833f198 (before)
and 3f6643e (after) using temporary ``git worktree`` checkouts. A shallow clone cannot supply
them, and nothing is substituted: this script fails instead. ``git worktree`` needs no
``user.name``/``user.email``; no commit is created.

    python scripts/ci/preflight_history.py [--root DIR]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

BEFORE_COMMIT = "833f198e1758f4c7450656737c97f3ded68bd089"
AFTER_COMMIT = "3f6643e75f505bd89053663625c14a060d4ac5e7"


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )


def check(root: Path) -> list[str]:
    """Return a list of problems (empty when the history is complete)."""
    problems: list[str] = []
    shallow = _git(root, "rev-parse", "--is-shallow-repository")
    if shallow.returncode != 0:
        return [f"not a usable git repository: {shallow.stderr.strip()}"]
    if shallow.stdout.strip() != "false":
        problems.append("repository is shallow (use actions/checkout with fetch-depth: 0)")
    for name, sha in (("before", BEFORE_COMMIT), ("after", AFTER_COMMIT)):
        if _git(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            problems.append(f"{name} commit {sha[:7]} is not present in this clone")
    if not problems and _git(root, "merge-base", "--is-ancestor", AFTER_COMMIT, "HEAD").returncode:
        problems.append(f"commit {AFTER_COMMIT[:7]} is not an ancestor of HEAD")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    problems = check(args.root.resolve())
    for problem in problems:
        print(f"PREFLIGHT: {problem}")
    if problems:
        print("PREFLIGHT: FAIL (full history required for demo-arc and the arc E2E)")
        return 1
    print(
        "PREFLIGHT: PASS (full history; 833f198, 3f6643e present; 3f6643e is an ancestor of HEAD)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
