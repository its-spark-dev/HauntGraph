#!/usr/bin/env python3
"""Fail unless a pytest JUnit XML shows tests ran with zero failures/errors/skips/xfails
(pytest reports xfail as ``skipped`` in JUnit XML). Stdlib only.

    python scripts/ci/assert_no_skips.py backend/junit.xml
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET  # noqa: S405 - trusted local pytest output


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = ET.parse(argv[0]).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = sum(int(s.get("tests", 0)) for s in suites)
    bad = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("failures", "errors", "skipped")}
    print(f"pytest results: {total} tests, {bad}")
    if total == 0 or any(bad.values()):
        print("ASSERT-NO-SKIPS: FAIL (need >0 tests and zero failures/errors/skips/xfails)")
        return 1
    print("ASSERT-NO-SKIPS: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
