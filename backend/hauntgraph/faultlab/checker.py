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

**Bound proposition (Preflight 2).** A checker instance is bound to ONE
``(ContractCondition, contract_version)``. The query is DERIVED from
``condition.predicate``: ``exists`` (any committed row) and ``equals`` (a row
whose ``content`` equals the string ``expected``). Any other operator, or a
non-string ``equals`` expected value, yields ``checker_error`` (unsupported
predicate); it is never guessed. ``condition_binding`` is
:func:`hauntgraph.engine.identity.condition_binding_digest` of the bound pair
and is stamped (MAC-covered) on every completed-read Observation, so two
observations answering different predicates can never be one proposition.
``check`` accepts no per-call predicate, expected value or condition id.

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
from hauntgraph.engine.identity import INDEPENDENT_CHECKER_SOURCE, condition_binding_digest
from hauntgraph.faultlab.report_db import RunReportDB
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import ObservationType
from hauntgraph.models.evidence import Observation
from hauntgraph.store.repository import EvidenceRepository

# ``INDEPENDENT_CHECKER_SOURCE`` (the trusted, server-controlled Observation
# source; not a parameter anywhere) is defined once in ``engine.identity`` and
# re-exported here.


class _UnsupportedPredicateError(Exception):
    """The bound predicate cannot be evaluated by this checker."""


class IndependentChecker:
    """Reads committed report-DB state on its own connection and records it."""

    def __init__(
        self,
        *,
        db: RunReportDB,
        repo: EvidenceRepository,
        clock: VirtualClock,
        condition: ContractCondition,
        contract_version: str,
        is_fixture: bool = False,
    ) -> None:
        """Bind the report DB, repository, clock and ONE (condition, version).

        ``is_fixture`` is stamped on EVERY Observation this checker writes
        (including ``checker_error``). It defaults to False on purpose: a future
        checker over a real artifact must not be mislabeled as a fixture. Scenario
        code passes True (see ``phantom_success.make_scenario_checker``). The flag
        is a labeling flag only; it is not covered by the provenance MAC.
        """
        self._is_fixture = is_fixture
        self._condition = condition.model_copy(deep=True)
        self._contract_version = contract_version
        self._binding = condition_binding_digest(self._condition, contract_version)
        self._db = db
        self._repo = repo
        self._clock = clock
        self._writer = repo.trusted_observation_writer()

    @property
    def condition_binding(self) -> str:
        """Digest of the bound (condition, contract_version, predicate)."""
        return self._binding

    def _match_predicate(self, rows: list[tuple]) -> int:
        """Count rows satisfying the bound predicate; raise on unsupported ones."""
        pred = self._condition.predicate
        if pred.operator == "exists":
            return len(rows)
        if pred.operator == "equals" and isinstance(pred.expected, str):
            return sum(1 for r in rows if r[1] == pred.expected)
        raise _UnsupportedPredicateError(pred.operator)

    def _read_committed_state(self) -> tuple[int, str]:
        """Read committed report rows in ONE read transaction.

        Returns ``(matching_row_count, snapshot_id)``. The count and the digest
        come from the same rows in the same transaction, so the digest describes
        exactly what the verdict observed. The digest covers the whole table (not
        the predicate filter), so different predicates over one committed state
        share a snapshot id (and differ in ``condition_binding``).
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
        return self._match_predicate(rows), snapshot_id

    def check(
        self,
        *,
        execution_id: str,
        window_start: datetime,
        window_ms: int,
    ) -> Observation:
        """Take one committed read, persist and return the resulting Observation."""
        expiry = self._clock.window_expiry(window_start, window_ms)
        capture_ts = self._clock.now()
        checked_at = capture_ts.isoformat()

        obs_type: ObservationType
        snapshot_id: str | None = None
        try:
            count, snapshot_id = self._read_committed_state()
        except (sqlite3.Error, OSError, _UnsupportedPredicateError) as exc:
            snapshot_id = None
            obs_type = "checker_error"
            payload: dict = {
                "error": type(exc).__name__,
                "note": (
                    "unsupported predicate"
                    if isinstance(exc, _UnsupportedPredicateError)
                    else "committed read could not complete"
                ),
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
            condition_id=self._condition.id,
            source=INDEPENDENT_CHECKER_SOURCE,
            observation_type=obs_type,
            capture_ts=capture_ts,
            # Re-stamped atomically by the repository insert.
            ingestion_seq=0,
            ingestion_ts=capture_ts,
            audit_ts=datetime.now(UTC),
            classification="Recorded_Fact",
            is_fixture=self._is_fixture,
            payload=payload,
        )
        if snapshot_id is None:
            return self._repo.insert_observation(obs)
        return self._writer.insert_checker_observation(
            obs,
            source_of_truth_id=self._db.report_db_identity,
            snapshot_id=snapshot_id,
            condition_binding=self._binding,
        )


__all__ = ["INDEPENDENT_CHECKER_SOURCE", "IndependentChecker"]
