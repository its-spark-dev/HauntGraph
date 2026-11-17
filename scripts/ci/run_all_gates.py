#!/usr/bin/env python3
"""Run every release gate (hygiene, no-paid-LLM, determinism, demo smoke) to completion,
then print a summary. Exit 1 if any gate failed. Stdlib only.

    python scripts/ci/run_all_gates.py [--python PY]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

GATES = ("check_hygiene", "no_paid_llm_gate", "determinism_gate", "demo_smoke")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=_common.default_python())
    args = parser.parse_args(argv)
    here = Path(__file__).resolve().parent
    env = _common.clean_env()
    results: dict[str, int] = {}
    for gate in GATES:
        print(f"\n===== {gate} =====", flush=True)
        cmd = [args.python, str(here / f"{gate}.py")]
        if gate != "check_hygiene":
            cmd += ["--python", args.python]
        results[gate] = subprocess.run(cmd, env=env, check=False).returncode
    print("\n===== GATE SUMMARY =====")
    for gate, rc in results.items():
        print(f"  {gate:<18} {'PASS' if rc == 0 else f'FAIL (rc={rc})'}")
    return 0 if all(rc == 0 for rc in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
