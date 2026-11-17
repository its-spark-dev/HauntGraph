#!/usr/bin/env python3
"""Demo smoke gate (stdlib only): the `make demo` slice must exit 0, print
``RESULT: PASS`` and the expected Before/After outcomes in its JSON.

    python scripts/ci/demo_smoke.py [--python PY] [--root DIR]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402


def expectation_failures(result: dict[str, Any]) -> list[str]:
    """Return a message per violated expectation on the slice JSON (empty == ok)."""
    cmp_ = result.get("comparison", {})
    fix = cmp_.get("fix_evidence", {})
    expected = {
        "before verdict == VIOLATION": cmp_.get("before_verdict") == "VIOLATION",
        "before alignment == OVERCLAIM": cmp_.get("before_alignment") == "OVERCLAIM",
        "after verdict == VERIFIED": cmp_.get("after_verdict") == "VERIFIED",
        "after alignment == MATCH": cmp_.get("after_alignment") == "MATCH",
        "equivalence.equivalent is true": cmp_.get("equivalence", {}).get("equivalent") is True,
        "fix evidence status == unverified": fix.get("status") == "unverified",
        "all embedded checks passed": bool(result.get("checks"))
        and all(c.get("passed") for c in result["checks"]),
    }
    return [name for name, ok in expected.items() if not ok]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=_common.REPO_ROOT)
    parser.add_argument("--python", default=_common.default_python())
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="hg_smoke_") as tmp:
        proc = _common.run(
            [args.python, "-m", _common.DEMO_MODULE, "--json", "-",
             "--db", str(Path(tmp) / "evidence.sqlite3")],
            cwd=args.root.resolve() / "backend",
            env=_common.clean_env(),
        )  # fmt: skip
    problems: list[str] = []
    if proc.returncode != 0:
        problems.append(f"demo exit code {proc.returncode}")
    if "RESULT: PASS" not in proc.stderr:  # summary goes to stderr with --json -
        problems.append("summary text lacks 'RESULT: PASS'")
    try:
        problems.extend(expectation_failures(json.loads(proc.stdout)))
    except json.JSONDecodeError as exc:
        problems.append(f"stdout is not JSON: {exc}")
    for p in problems:
        print(f"  FAILED: {p}")
    print(f"DEMO-SMOKE: {'FAIL' if problems else 'PASS'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
