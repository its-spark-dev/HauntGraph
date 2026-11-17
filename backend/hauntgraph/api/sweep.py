"""Stale per-run report DB sweep (Task 15.2).

Normal runs delete their own report DB on teardown. This sweep removes only the
leftovers of crashed runs. It is confined to ``<tmp>/hauntgraph/reports``, touches
only regular (non-symlink) files named like a run DB, and only when older than the
threshold, so it can never reach the evidence DB or anything else.
"""

from __future__ import annotations

import logging
import os
import re
import time

from hauntgraph.faultlab.report_db import reports_root

logger = logging.getLogger(__name__)

_RUN_FILE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"\.sqlite3(-journal|-wal|-shm)?$"
)


def sweep_stale_report_dbs(max_age_s: float, now: float | None = None) -> int:
    """Delete stale run report DB files; return how many were removed."""
    root = reports_root()
    if root.is_symlink() or not root.is_dir():
        return 0
    current = time.time() if now is None else now
    removed = 0
    with os.scandir(root) as entries:
        for entry in entries:
            if not _RUN_FILE.match(entry.name):
                continue
            try:
                st = entry.stat(follow_symlinks=False)
                if not entry.is_file(follow_symlinks=False) or current - st.st_mtime < max_age_s:
                    continue
                os.unlink(entry.path)
                removed += 1
            except OSError:
                logger.warning("could not sweep a stale report DB")
    return removed
