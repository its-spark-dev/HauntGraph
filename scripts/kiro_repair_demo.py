"""Driver for the Kiro repair demonstration (Task 17.2, local only).

    python scripts/kiro_repair_demo.py run --phase before|after
    python scripts/kiro_repair_demo.py compare --before EXE --after EXE [--prove-fix]

``run`` executes the REAL phantom_success scenario with the local ``kiro_repair_target``
implementation (same contract, fault ``on`` and seed 1234 as ``mcp_demo_db.py``) into
``backend/.hauntgraph-local/evidence.sqlite3`` with ``HAUNTGRAPH_GIT_REPO`` set to the
repository root. ``compare`` calls ``POST /fix-retest`` through the in-process app. Nothing
is fabricated: any failure exits nonzero with a message.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DB = REPO_ROOT / "backend" / ".hauntgraph-local" / "evidence.sqlite3"
IMPL = "kiro_repair_target"
SEED = 1234
ENV_GIT_REPO = "HAUNTGRAPH_GIT_REPO"


def _fail(message: str) -> int:
    print(f"kiro-repair-demo: {message}", file=sys.stderr)
    return 1


def cmd_run(phase: str) -> int:
    from hauntgraph.api.config import settings_from_env
    from hauntgraph.api.deps import open_repo
    from hauntgraph.api.limits import ApiLimits
    from hauntgraph.api.views import current_state
    from hauntgraph.engine.clock import ManualClock
    from hauntgraph.faultlab.phantom_success import compute_source_digest, observe_change_reference
    from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
    from hauntgraph.orchestration.single_run import (
        get_or_create_scenario_contract,
        run_single_implementation,
    )

    if not DB.exists():
        return _fail(f"{DB} does not exist; run `make mcp-demo-db` first")
    os.environ[ENV_GIT_REPO] = str(REPO_ROOT)
    settings = settings_from_env(db_path=DB, limits=ApiLimits.unlimited())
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
        return _fail("the run did not produce a manifest, verdict and alignment")
    digest = compute_source_digest(IMPL)
    _ref, reason = observe_change_reference(IMPL, digest, REPO_ROOT)
    print(f"phase:             {phase}")
    print(f"execution_id:      {run.execution_id}")
    print(f"current verdict:   {verdict.verdict}")
    print(f"current alignment: {alignment.alignment}")
    print(f"source_digest:     {manifest.source_digest}")
    if manifest.change_reference:
        print(f"change_reference:  {manifest.change_reference}")
    else:
        print(f"change_reference:  None ({reason})")
    return 0


def cmd_compare(before: str, after: str, prove_fix: bool) -> int:
    from fastapi.testclient import TestClient
    from hauntgraph.api.app import create_app
    from hauntgraph.api.config import settings_from_env
    from hauntgraph.api.deps import open_repo
    from hauntgraph.api.limits import ApiLimits

    if not DB.exists():
        return _fail(f"{DB} does not exist; run `make mcp-demo-db` first")
    os.environ[ENV_GIT_REPO] = str(REPO_ROOT)
    settings = settings_from_env(db_path=DB, limits=ApiLimits.unlimited())
    with open_repo(settings) as repo:
        manifest = repo.get_manifest(after)
    if manifest is None:
        return _fail(f"no manifest for after execution {after}")
    body: dict[str, object] = {
        "before_execution_id": before,
        "after_execution_id": after,
        "prove_fix": prove_fix,
    }
    if manifest.change_reference:
        body["claimed_change_reference"] = manifest.change_reference
    client = TestClient(
        create_app(db_path=DB, git_repo_path=REPO_ROOT, limits=ApiLimits.unlimited())
    )
    resp = client.post("/fix-retest", json=body)
    if resp.status_code != 200:
        return _fail(f"POST /fix-retest failed: HTTP {resp.status_code}: {resp.text}")
    print(json.dumps(resp.json(), indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the kiro_repair_target scenario into the local DB")
    run.add_argument("--phase", choices=("before", "after"), required=True)
    cmp_ = sub.add_parser("compare", help="POST /fix-retest for two executions")
    cmp_.add_argument("--before", required=True)
    cmp_.add_argument("--after", required=True)
    cmp_.add_argument("--prove-fix", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return cmd_run(args.phase)
        return cmd_compare(args.before, args.after, args.prove_fix)
    except Exception as exc:  # noqa: BLE001 - report and exit nonzero; never fabricate
        return _fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
