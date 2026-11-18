"""Child process of ``scripts/demo_arc.py``: ONE ``kiro_repair_target`` run into an evidence DB.

    python scripts/demo_arc_run.py --db DB --git-repo REPO

It uses whichever ``hauntgraph`` package is first on ``PYTHONPATH``. The parent points it
at the backend of a temporary ``git worktree`` for the historical BEFORE run, and at the
checked-out backend for the AFTER run. Only APIs that exist at both commits are used, and
nothing is fabricated: the verdict, alignment and ``change_reference`` come from the stored
records. It prints one JSON object on stdout and exits nonzero with a message on failure.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

IMPL = "kiro_repair_target"
SEED = 1234
ENV_GIT_REPO = "HAUNTGRAPH_GIT_REPO"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--git-repo", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        import hauntgraph
        from hauntgraph.api.config import settings_from_env
        from hauntgraph.api.deps import open_repo
        from hauntgraph.api.limits import ApiLimits
        from hauntgraph.api.views import current_state
        from hauntgraph.engine.clock import ManualClock
        from hauntgraph.faultlab.phantom_success import compute_source_digest
        from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
        from hauntgraph.orchestration.single_run import (
            get_or_create_scenario_contract,
            run_single_implementation,
        )

        os.environ[ENV_GIT_REPO] = str(args.git_repo)
        settings = settings_from_env(db_path=args.db, limits=ApiLimits.unlimited())
        clock = ManualClock(start=LOGICAL_START)
        with open_repo(settings, clock) as repo:
            contract = get_or_create_scenario_contract(repo, clock)
            run = run_single_implementation(
                repo,
                clock,
                contract,
                IMPL,
                seed=SEED,
                fault_enabled=True,
                git_repo_path=settings.git_repo_path,
            )
            manifest = repo.get_manifest(run.execution_id)
            verdict, alignment = current_state(repo, run.execution_id)
        if manifest is None or verdict is None or alignment is None:
            raise RuntimeError("the run did not produce a manifest, verdict and alignment")
        out = {
            "execution_id": run.execution_id,
            "verdict": str(verdict.verdict),
            "alignment": str(alignment.alignment),
            "source_digest": manifest.source_digest,
            "change_reference": manifest.change_reference,
            "expected_source_digest": compute_source_digest(IMPL),
            "hauntgraph_package": str(Path(hauntgraph.__file__).resolve()),
        }
    except Exception as exc:  # noqa: BLE001 - report and exit nonzero; never fabricate
        print(f"demo-arc-run: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
