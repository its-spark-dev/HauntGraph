"""Create a local evidence DB for the read-only MCP server demo (Task 17.2).

Runs the REAL buggy and corrected Phantom_Success scenarios and one POST /fix-retest
comparison through the real REST application code (in-process; no network, no LLM, no
static JSON), writing a fresh SQLite evidence DB. Refuses to overwrite an existing DB
unless ``--overwrite`` is given.

    python scripts/mcp_demo_db.py [--db PATH] [--overwrite]

The default path is ``backend/.hauntgraph-local/evidence.sqlite3`` (gitignored).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "backend" / ".hauntgraph-local" / "evidence.sqlite3"
RUN_URL = "/scenarios/phantom_success/run"


def build(db: Path) -> dict[str, str]:
    from fastapi.testclient import TestClient
    from hauntgraph.api.app import create_app
    from hauntgraph.api.limits import ApiLimits

    client = TestClient(create_app(db_path=db, limits=ApiLimits.unlimited()))
    ids: dict[str, str] = {}
    for key, impl in (("before_execution_id", "buggy"), ("after_execution_id", "corrected")):
        resp = client.post(RUN_URL, json={"impl": impl, "fault": "on", "seed": 1234})
        if resp.status_code != 200:
            raise RuntimeError(f"{impl} run failed: HTTP {resp.status_code}")
        ids[key] = resp.json()["execution_id"]
    resp = client.post(
        "/fix-retest",
        json={
            "before_execution_id": ids["before_execution_id"],
            "after_execution_id": ids["after_execution_id"],
        },
    )
    if resp.status_code != 200:
        raise RuntimeError(f"fix-retest failed: HTTP {resp.status_code}")
    ids["fix_retest_id"] = resp.json()["fix_retest_id"]
    return ids


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="evidence DB to create")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing DB")
    args = parser.parse_args(argv)
    db: Path = args.db
    if db.exists():
        if not args.overwrite:
            print(
                f"mcp-demo-db: {db} already exists; pass --overwrite (make: OVERWRITE=1) "
                "to replace it",
                file=sys.stderr,
            )
            return 1
        for suffix in ("", "-wal", "-shm", "-journal"):
            Path(f"{db}{suffix}").unlink(missing_ok=True)
    db.parent.mkdir(parents=True, exist_ok=True)
    ids = build(db)
    print(f"evidence DB:         {db}")
    print(f"before (buggy)  id:  {ids['before_execution_id']}")
    print(f"after (corrected) id: {ids['after_execution_id']}")
    print(f"fix_retest_id:       {ids['fix_retest_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
