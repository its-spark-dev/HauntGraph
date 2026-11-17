"""Per-session report root so concurrent pytest processes never share report DBs.

Without this, every session would use ``<tmp>/hauntgraph/reports``; a second pytest process
(or any local run) would then show up in this session's leak checks, sweeps and cleanups.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

_SESSION_DIR = Path(tempfile.mkdtemp(prefix="hauntgraph-pytest-"))
os.environ["HAUNTGRAPH_REPORTS_ROOT"] = str(_SESSION_DIR / "hauntgraph" / "reports")


def pytest_unconfigure(config: object) -> None:
    shutil.rmtree(_SESSION_DIR, ignore_errors=True)
