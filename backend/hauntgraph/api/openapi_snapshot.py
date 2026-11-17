"""Committed OpenAPI contract snapshot (Task 12.2).

``python -m hauntgraph.api.openapi_snapshot`` (or ``make openapi``) regenerates
``backend/openapi.snapshot.json`` from ``create_app()``. The frontend types against
that file, and a test fails when it is stale. Generation never opens or creates an
evidence DB: the app only records the configured path.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI

from hauntgraph.api.app import create_app

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "openapi.snapshot.json"


def dump_openapi(app: FastAPI) -> str:
    """Canonical JSON: sorted keys, indent 2, trailing newline."""
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def generate() -> str:
    """The snapshot text for a fresh app on a throwaway (never created) DB path."""
    with tempfile.TemporaryDirectory() as tmp:
        return dump_openapi(create_app(db_path=Path(tmp) / "unused.sqlite3"))


def main() -> int:
    SNAPSHOT_PATH.write_text(generate(), encoding="utf-8")
    print(f"wrote {SNAPSHOT_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
