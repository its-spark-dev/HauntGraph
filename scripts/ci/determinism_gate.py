#!/usr/bin/env python3
"""Determinism gate (stdlib only).

Runs the Phantom_Success demo TWICE as separate fresh processes, each with its own
fresh evidence DB and ``--json -`` output, for each clock mode, and requires the two
results to be identical after removing ONLY the run-unique values listed below.

What legitimately differs between two fresh runs (verified empirically by diffing runs
and by reading ``faultlab/checker.py`` / ``engine/equivalence.py``):

* ULID ids (``ctr_/cnd_/exe_/mft_/clm_/tli_/obs_/vdt_/aln_/fnd_``) and UUIDs
  (``report_db_identity``, ``source_of_truth_id``): generated per run. They are NOT
  dropped; they are replaced by ``<ID n>`` where ``n`` is the order of first appearance.
  Cross-references (which finding cites which observation, which condition a per-condition
  key names) must therefore still line up identically in both runs.
* ``snapshot_id`` and ``comparison.equivalence.{before,after}_digest``: sha256 values whose
  preimage includes the per-run report-DB UUID / contract ULID. Same first-appearance
  mapping, so "the two buggy observations share one snapshot" and "before digest == after
  digest" are still enforced; only the concrete hash differs per run.
* ``evidence_db_path``: the run's own fresh DB path. Dropped.
* Accelerated clock ONLY: every timestamp (``*_ts``, ``capture_ts``, ``recorded_at``,
  ``evaluation_time``, ``window_start``) embeds real elapsed wall time (AcceleratedClock,
  factor 1.0), differing by microseconds to milliseconds. Dropped for that mode only. In
  ``manual`` mode timestamps are fully logical and ARE compared.

Everything else is compared exactly: verdicts, alignments, per-condition results,
observation types, tool-invocation outcomes/attempts, claim statuses, the six-field
equivalence result, fix evidence, source / logical-input / fault-config digests, fixture
flags, clock mode, window sizes, check results and contract bindings.

Accelerated outcome fields could be timing sensitive in principle (the buggy run's second
check happens at a logical window end that is advanced arithmetically, so it is not).
The gate compares the actual outcomes in both runs and fails if they ever differ.

    python scripts/ci/determinism_gate.py [--python PY] [--root DIR] [--clocks manual accelerated]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

CLOCKS = ("manual", "accelerated")
_ID = re.compile(
    r"\b[a-z]{3}_[0-9A-Z]{26}\b"
    r"|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: Leaf keys whose 64-hex values derive from run-unique inputs (mapped, not dropped).
RUN_DERIVED_HASH_KEYS = frozenset({"snapshot_id", "before_digest", "after_digest"})
#: Top-level keys dropped in every mode.
DROPPED_KEYS = frozenset({"evidence_db_path"})
#: Leaf keys dropped only in accelerated mode (real elapsed time leaks into them).
WALL_TIME_KEYS = frozenset(
    {"capture_ts", "recorded_at", "evaluation_time", "window_start", "start_ts", "end_ts"}
)

Runner = Callable[[str, int], dict[str, Any]]


def normalize(result: dict[str, Any], clock: str) -> dict[str, Any]:
    """Return ``result`` with run-unique values canonicalised/removed (see module doc)."""
    ids: dict[str, str] = {}
    hashes: dict[str, str] = {}

    def sub_ids(text: str) -> str:
        return _ID.sub(lambda m: ids.setdefault(m.group(0), f"<ID {len(ids)}>"), text)

    def walk(node: Any, key: str | None = None) -> Any:
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k in WALL_TIME_KEYS and clock == "accelerated":
                    continue
                out[sub_ids(k)] = walk(v, k)
            return out
        if isinstance(node, list):
            return [walk(v, key) for v in node]
        if isinstance(node, str):
            if key in RUN_DERIVED_HASH_KEYS and _HEX64.match(node):
                return hashes.setdefault(node, f"<HASH {len(hashes)}>")
            return sub_ids(node)
        return node

    return walk({k: v for k, v in result.items() if k not in DROPPED_KEYS})


def diff(a: Any, b: Any, path: str = "$") -> list[str]:
    if type(a) is not type(b):
        return [f"{path}: {a!r} != {b!r}"]
    if isinstance(a, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: present in only one run")
            else:
                out.extend(diff(a[k], b[k], f"{path}.{k}"))
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [
            d for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in diff(x, y, f"{path}[{i}]")
        ]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def compare_runs(first: dict[str, Any], second: dict[str, Any], clock: str) -> list[str]:
    """Differences (empty list == deterministic) between two raw slice JSON results."""
    return diff(normalize(first, clock), normalize(second, clock))


def check_all(runner: Runner, clocks: tuple[str, ...] = CLOCKS) -> dict[str, list[str]]:
    """Run ``runner(clock, run_index)`` twice per clock; return diffs per clock."""
    return {c: compare_runs(runner(c, 1), runner(c, 2), c) for c in clocks}


def subprocess_runner(python: str, root: Path) -> Runner:
    def run_once(clock: str, index: int) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix=f"hg_det_{clock}_{index}_") as tmp:
            proc = _common.run(
                [python, "-m", _common.DEMO_MODULE, "--clock", clock, "--json", "-",
                 "--db", str(Path(tmp) / "evidence.sqlite3")],
                cwd=root / "backend",
                env=_common.clean_env(),
            )  # fmt: skip
        if proc.returncode != 0:
            raise RuntimeError(f"demo exited {proc.returncode} ({clock} #{index}):\n{proc.stderr}")
        return json.loads(proc.stdout)

    return run_once


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=_common.REPO_ROOT)
    parser.add_argument("--python", default=_common.default_python())
    parser.add_argument("--clocks", nargs="+", default=list(CLOCKS), choices=CLOCKS)
    args = parser.parse_args(argv)
    try:
        results = check_all(subprocess_runner(args.python, args.root.resolve()), tuple(args.clocks))
    except (RuntimeError, json.JSONDecodeError) as exc:
        print(f"DETERMINISM: FAIL ({exc})")
        return 1
    failed = False
    for clock, diffs in results.items():
        print(f"clock={clock}: {'identical' if not diffs else f'{len(diffs)} difference(s)'}")
        for d in diffs:
            print(f"  DIFF {d}")
        failed |= bool(diffs)
    print(f"DETERMINISM: {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
