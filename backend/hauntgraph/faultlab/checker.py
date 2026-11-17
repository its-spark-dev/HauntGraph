"""Independent committed-read checker (Task 9.3).

The checker is the SOLE author of Observations on the Phantom_Success path. It
opens its OWN separate, read-only SQLite connection to the run-scoped report
database (Task 9.1 :class:`RunReportDB`) and reads COMMITTED rows directly.

**What it never touches.** The checker's API accepts no tool return value, no
agent claim, and no in-memory write state. Its only evidence is what a separate
connection can see in the committed file, so a rolled-back write is invisible by
construction (SQLite isolates uncommitted/rolled-back data from other
connections).

**Observation production rules** (``expiry = clock.window_expiry(start, ms)``,
``now = clock.now()`` in the LOGICAL domain):

* committed row present                -> ``positive``;
* absent and ``now <  expiry``         -> ``provisional_negative``;
* absent and ``now >= expiry``         -> ``authoritative_negative`` (a completed
  read confirming absence at/after the deadline);
* the read cannot complete (missing DB, missing table, locked, ...) ->
  ``checker_error``. An error is never converted into a negative, so Stage 1
  maps it to INCONCLUSIVE and never to a fabricated VIOLATION.

**Server-assigned provenance.** ``source`` is the module constant
:data:`INDEPENDENT_CHECKER_SOURCE`. No method accepts a caller-supplied source,
so a claim/agent string cannot label an Observation as independent.

**Logical time.** ``capture_ts`` is the injected ``VirtualClock.now()`` taken at
the read. The checker never sleeps; callers reach the deadline by calling
``clock.advance(...)``. ``audit_ts`` is wall-clock, display-only.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from hauntgraph.engine.clock import VirtualClock
from hauntgraph.engine.identity import INDEPENDENT_CHECKER_SOURCE
from hauntgraph.faultlab.report_db import RunReportDB
from hauntgraph.models.enums import ObservationType
from hauntgraph.models.evidence import Observation
from hauntgraph.store.repository import EvidenceRepository

# ``INDEPENDENT_CHECKER_SOURCE`` (the trusted, server-controlled Observation
# source; not a parameter anywhere) is defined once in ``engine.identity`` and
# re-exported here.


class IndependentChecker:
    """Reads committed report-DB state on its own connection and records it."""

    def __init__(
        self,
        *,
        db: RunReportDB,
        repo: EvidenceRepository,
        clock: VirtualClock,
    ) -> None:
        """Bind the run-scoped report DB, the evidence repository and the clock."""
        self._db = db
        self._repo = repo
        self._clock = clock

    def _read_committed_row_count(self, expected_content: str | None) -> int:
        """Open a fresh read-only connection and count committed report rows."""
        uri = f"{self._db.path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            if expected_content is None:
                row = conn.execute("SELECT COUNT(*) FROM report").fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) FROM report WHERE content = ?", (expected_content,)
                ).fetchone()
            return int(row[0])
        finally:
            conn.close()

    def check(
        self,
        *,
        execution_id: str,
        window_start: datetime,
        window_ms: int,
        condition_id: str | None = None,
        expected_content: str | None = None,
    ) -> Observation:
        """Take one committed read, persist and return the resulting Observation."""
        expiry = self._clock.window_expiry(window_start, window_ms)
        capture_ts = self._clock.now()
        checked_at = capture_ts.isoformat()

        obs_type: ObservationType
        try:
            count = self._read_committed_row_count(expected_content)
        except (sqlite3.Error, OSError) as exc:
            obs_type = "checker_error"
            payload: dict = {
                "error": type(exc).__name__,
                "note": "committed read could not complete",
                "source": INDEPENDENT_CHECKER_SOURCE,
                "checked_at": checked_at,
            }
        else:
            if count > 0:
                obs_type = "positive"
            elif capture_ts >= expiry:
                obs_type = "authoritative_negative"
            else:
                obs_type = "provisional_negative"
            payload = {
                "present": count > 0,
                "row_count": count,
                "source": INDEPENDENT_CHECKER_SOURCE,
                "checked_at": checked_at,
            }

        obs = Observation(
            execution_id=execution_id,
            condition_id=condition_id,
            source=INDEPENDENT_CHECKER_SOURCE,
            observation_type=obs_type,
            capture_ts=capture_ts,
            # Re-stamped atomically by the repository insert.
            ingestion_seq=0,
            ingestion_ts=capture_ts,
            audit_ts=datetime.now(UTC),
            classification="Recorded_Fact",
            payload=payload,
        )
        return self._repo.insert_observation(obs)


__all__ = ["INDEPENDENT_CHECKER_SOURCE", "IndependentChecker"]
