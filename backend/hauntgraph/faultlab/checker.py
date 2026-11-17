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

**Server-controlled identity (Task 6.4).** A completed read is written through
the repository's trusted writer capability, which stamps ``producer_id``, the
run-scoped ``source_of_truth_id`` (``RunReportDB.report_db_identity``), a
``snapshot_id`` and an HMAC. ``snapshot_id`` is the sha256 of the canonical
rows of the report table read inside the SAME read transaction that produced
the verdict (plus the DB identity), so equal committed state gives an equal id
and different committed state gives a different id, independent of
``capture_ts`` or any caller label. A ``checker_error`` read observed no state,
so it has no snapshot identity and goes through the generic (untagged) path.

**Logical time.** ``capture_ts`` is the injected ``VirtualClock.now()`` taken at
the read. The checker never sleeps; callers reach the deadline by calling
``clock.advance(...)``. ``audit_ts`` is wall-clock, display-only.
"""

from __future__ import annotations

import hashlib
import json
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
        self._writer = repo.trusted_observation_writer()

    def _read_committed_state(self, expected_content: str | None) -> tuple[int, str]:
        """Read committed report rows in ONE read transaction.

        Returns ``(matching_row_count, snapshot_id)``. The count and the digest
        come from the same rows in the same transaction, so the digest describes
        exactly what the verdict observed. The digest covers the whole table (not
        the ``expected_content`` filter), so different predicates over one
        committed state share a snapshot id.
        """
        uri = f"{self._db.path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, isolation_level=None)
        try:
            conn.execute("BEGIN")
            rows = conn.execute("SELECT id, content, created_at FROM report ORDER BY id").fetchall()
            conn.execute("COMMIT")
        finally:
            conn.close()
        canonical = json.dumps(
            ["hg-snapshot-v1", self._db.report_db_identity, [list(r) for r in rows]],
            separators=(",", ":"),
            ensure_ascii=True,
        )
        snapshot_id = hashlib.sha256(canonical.encode("ascii")).hexdigest()
        count = sum(1 for r in rows if expected_content is None or r[1] == expected_content)
        return count, snapshot_id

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
        snapshot_id: str | None = None
        try:
            count, snapshot_id = self._read_committed_state(expected_content)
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
        if snapshot_id is None:
            return self._repo.insert_observation(obs)
        return self._writer.insert_checker_observation(
            obs,
            source_of_truth_id=self._db.report_db_identity,
            snapshot_id=snapshot_id,
        )


__all__ = ["INDEPENDENT_CHECKER_SOURCE", "IndependentChecker"]
