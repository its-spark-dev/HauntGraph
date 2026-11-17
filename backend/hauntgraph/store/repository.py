"""Evidence_Store repository layer (Task 3.2).

This module sits directly on top of the Task 3.1 schema
(:mod:`hauntgraph.store.schema`) and the Pydantic record models
(:mod:`hauntgraph.models`). It provides :class:`EvidenceRepository`: a thin
insert + read-back layer that persists each distinct record type into its own
table and reads it back into the matching model, preserving the stable
typed-ULID id and round-tripping every field.

Three repository concerns the schema layer deliberately left to Task 3.2 are
implemented here:

**1. Globally monotonic ingestion marker (``ingestion_seq``).**
Every ingested evidence record (``Observation``, ``ExecutionClaim``,
``ToolInvocation``) is stamped with a strictly increasing, gap-tolerant but
never-duplicated integer sequence. The source of truth is a dedicated,
repository-internal single-row ``ingestion_counter`` table (created idempotently
from the repository — the schema task owns the *evidence* tables, a counter is a
repository concern). Each stamp is produced inside a ``BEGIN IMMEDIATE`` write
transaction that acquires SQLite's reserved write lock before reading, so two
connections against the same database file cannot interleave and hand out the
same number. Because the counter lives in the database (not a Python attribute),
the sequence:

* is strictly increasing with no duplicates (single writer at a time, atomic
  ``UPDATE ... RETURNING``);
* preserves ingestion order across *separate* connections (the lock serialises
  them and the committed counter is visible to the next writer);
* survives process restart — on open the counter is re-seeded to the maximum
  ``ingestion_seq`` already persisted across every evidence table, so a fresh
  repository continues from the stored max rather than restarting at 0/1.

**2. Logical ingestion time (``ingestion_ts``).**
Stamped from an injected :class:`~hauntgraph.engine.clock.VirtualClock` at
write time — never from wall-clock audit time. Tests inject a
:class:`~hauntgraph.engine.clock.ManualClock`; the default is a
:class:`~hauntgraph.engine.clock.RealTimeClock`. The display-only ``audit_ts``
may carry real wall-clock time but is never used for ordering or verdict logic.

**3. Insert-only ``run_manifest``.**
:meth:`EvidenceRepository.insert_manifest` inserts exactly one manifest per
execution. A second insert for the same ``execution_id`` raises
:class:`ManifestAlreadyExistsError` and leaves the stored row unchanged. No
update/delete/mutating manifest method is exposed anywhere on the repository.

**Strict record separation.** ``ExecutionClaim``, ``Observation`` and
``ToolInvocation`` have *separate* insert methods writing to *separate* tables;
no method converts one record type into another.

Scope note: this is Task 3.2 only. Superseded/absent retention and
evidence-gap findings (Task 3.3) and any verdict/alignment evaluation logic are
intentionally NOT implemented here.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from hauntgraph.engine.clock import RealTimeClock, VirtualClock
from hauntgraph.models.evidence import (
    ExecutionClaim,
    Observation,
    RunManifest,
    ToolInvocation,
)
from hauntgraph.store.schema import connect, connect_memory, create_schema, enable_foreign_keys

#: Evidence tables that persist an ``ingestion_seq`` column. Used to re-seed the
#: persistent counter on open so the sequence continues across restarts. The
#: ``execution_claim`` schema does not store a seq column (it keeps a single
#: ``recorded_at``), so a claim still advances the shared counter at write time
#: but contributes no stored seq to the restart seed.
_SEQ_BEARING_TABLES = ("observation", "tool_invocation")

#: Repository-internal counter table DDL. Created idempotently from the
#: repository; the schema task owns the evidence tables, the counter is a
#: repository concern and is intentionally kept out of ``schema.py``.
_COUNTER_DDL = """
CREATE TABLE IF NOT EXISTS ingestion_counter (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    seq INTEGER NOT NULL
);
"""


class ManifestAlreadyExistsError(Exception):
    """Raised when a second RunManifest is inserted for one ``execution_id``.

    ``run_manifest`` is insert-only: exactly one manifest per execution. The
    already-stored row is left unchanged when this is raised.
    """


def _iso(value: datetime) -> str:
    """Serialize a timezone-aware datetime to an ISO-8601 string for storage."""
    return value.isoformat()


def _dt(value: str | None) -> datetime | None:
    """Parse a stored ISO-8601 string back into a datetime (or ``None``)."""
    if value is None:
        return None
    return datetime.fromisoformat(value)


class EvidenceRepository:
    """Insert + read-back layer over the Evidence_Store schema.

    The repository owns a single SQLite connection with foreign keys enforced.
    Construct it with :meth:`open` (file-backed) or :meth:`open_memory`
    (in-memory), or pass an existing connection to the constructor. A
    :class:`~hauntgraph.engine.clock.VirtualClock` is injected to stamp the
    logical ``ingestion_ts``; the default is a wall-clock
    :class:`~hauntgraph.engine.clock.RealTimeClock`, and tests inject a
    deterministic :class:`~hauntgraph.engine.clock.ManualClock`.
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: VirtualClock | None = None,
    ) -> None:
        """Wrap ``conn`` (FK-enforced) and ensure schema + counter exist.

        ``clock`` supplies the logical ``ingestion_ts`` at write time; it
        defaults to :class:`~hauntgraph.engine.clock.RealTimeClock`.
        """
        self._conn = conn
        self._clock: VirtualClock = clock if clock is not None else RealTimeClock()
        # Autocommit mode: we drive transactions explicitly. This lets
        # ``_next_seq`` issue its own BEGIN IMMEDIATE (acquiring the reserved
        # write lock before reading the counter) without colliding with the
        # implicit transaction the stdlib sqlite3 module would otherwise open.
        self._conn.isolation_level = None
        # Wait (rather than immediately raising "database is locked") when a
        # concurrent writer on another connection holds the reserved lock, so
        # cross-connection ingestion is serialised deterministically.
        self._conn.execute("PRAGMA busy_timeout = 5000")
        # Enforce FK on this connection (every repository connection, per task).
        enable_foreign_keys(self._conn)
        # Ensure the evidence schema and the repository-internal counter exist,
        # then seed the counter from the persisted max so restarts continue.
        create_schema(self._conn)
        self._ensure_counter()

    # -- construction helpers ------------------------------------------------

    @classmethod
    def open(cls, path: str, clock: VirtualClock | None = None) -> EvidenceRepository:
        """Open a file-backed repository at ``path`` with FK enforcement ON."""
        return cls(connect(path), clock=clock)

    @classmethod
    def open_memory(cls, clock: VirtualClock | None = None) -> EvidenceRepository:
        """Open an in-memory repository with FK enforcement ON."""
        return cls(connect_memory(), clock=clock)

    @property
    def connection(self) -> sqlite3.Connection:
        """The underlying FK-enforced SQLite connection (read access)."""
        return self._conn

    def close(self) -> None:
        """Close the underlying connection."""
        self._conn.close()

    # -- monotonic ingestion counter ----------------------------------------

    def _ensure_counter(self) -> None:
        """Create the counter table and seed it from the persisted max.

        Seeding from ``max(ingestion_seq)`` across every evidence table is what
        makes the sequence survive a process restart: a brand-new repository on
        an existing database continues from the stored maximum rather than
        resetting to 0/1.
        """
        self._conn.execute(_COUNTER_DDL)
        persisted_max = self._persisted_max_seq()
        row = self._conn.execute("SELECT seq FROM ingestion_counter WHERE id = 1").fetchone()
        if row is None:
            self._conn.execute(
                "INSERT INTO ingestion_counter (id, seq) VALUES (1, ?)",
                (persisted_max,),
            )
        elif row[0] < persisted_max:
            # Defensive: never hand out a value already present in the store.
            self._conn.execute(
                "UPDATE ingestion_counter SET seq = ? WHERE id = 1",
                (persisted_max,),
            )
        self._conn.commit()

    def _persisted_max_seq(self) -> int:
        """Return the greatest ``ingestion_seq`` persisted across all tables."""
        best = 0
        for table in _SEQ_BEARING_TABLES:
            (value,) = self._conn.execute(
                f"SELECT COALESCE(MAX(ingestion_seq), 0) FROM {table}"  # noqa: S608
            ).fetchone()
            best = max(best, int(value))
        return best

    def _next_seq(self) -> int:
        """Atomically allocate the next globally monotonic ingestion sequence.

        A ``BEGIN IMMEDIATE`` transaction takes SQLite's reserved write lock
        *before* reading the counter, so concurrent writers on separate
        connections to the same file are serialised and can never observe or
        return the same number. The allocation and commit happen together, so
        the next writer always sees the committed value.
        """
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            cur = self._conn.execute(
                "UPDATE ingestion_counter SET seq = seq + 1 WHERE id = 1 RETURNING seq"
            )
            (seq,) = cur.fetchone()
            self._conn.commit()
            return int(seq)
        except Exception:
            self._conn.rollback()
            raise

    # -- Observation (independent capture) ----------------------------------

    def insert_observation(self, obs: Observation) -> Observation:
        """Persist an :class:`Observation`, stamping seq + logical ingestion_ts.

        Returns a copy carrying the assigned ``ingestion_seq`` and
        ``ingestion_ts`` (logical, from the injected clock).
        """
        seq = self._next_seq()
        ingestion_ts = self._clock.now()
        stored = obs.model_copy(update={"ingestion_seq": seq, "ingestion_ts": ingestion_ts})
        self._conn.execute(
            "INSERT INTO observation "
            "(id, execution_id, condition_id, source, observation_type, "
            " capture_ts, ingestion_seq, ingestion_ts, audit_ts, is_fixture, "
            " timestamp_trusted, classification, status, payload_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                stored.id,
                stored.execution_id,
                stored.condition_id,
                stored.source,
                stored.observation_type,
                _iso(stored.capture_ts),
                stored.ingestion_seq,
                _iso(stored.ingestion_ts),
                _iso(stored.audit_ts) if stored.audit_ts else None,
                int(stored.is_fixture),
                int(stored.timestamp_trusted),
                stored.classification,
                stored.status,
                json.dumps(stored.payload),
            ),
        )
        self._conn.commit()
        return stored

    def get_observation(self, observation_id: str) -> Observation | None:
        """Read back one Observation by id, or ``None`` if absent."""
        row = self._conn.execute(
            "SELECT * FROM observation WHERE id = ?", (observation_id,)
        ).fetchone()
        if row is None:
            return None
        return Observation(
            id=row["id"],
            execution_id=row["execution_id"],
            condition_id=row["condition_id"],
            source=row["source"],
            observation_type=row["observation_type"],
            capture_ts=_dt(row["capture_ts"]),
            ingestion_seq=row["ingestion_seq"],
            ingestion_ts=_dt(row["ingestion_ts"]),
            audit_ts=_dt(row["audit_ts"]),
            is_fixture=bool(row["is_fixture"]),
            timestamp_trusted=bool(row["timestamp_trusted"]),
            classification=row["classification"],
            status=row["status"],
            payload=json.loads(row["payload_json"]),
        )

    # -- ExecutionClaim (self-report) ---------------------------------------

    def insert_claim(self, claim: ExecutionClaim) -> ExecutionClaim:
        """Persist an :class:`ExecutionClaim`, stamping seq + logical ingestion_ts.

        A claim is strictly separate from an Observation: this path only ever
        writes the ``execution_claim`` table.
        """
        seq = self._next_seq()
        ingestion_ts = self._clock.now()
        stored = claim.model_copy(update={"ingestion_seq": seq, "ingestion_ts": ingestion_ts})
        self._conn.execute(
            "INSERT INTO execution_claim "
            "(id, execution_id, reported_status, detail_json, recorded_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                stored.id,
                stored.execution_id,
                stored.reported_status,
                json.dumps(stored.detail),
                _iso(stored.ingestion_ts),
            ),
        )
        self._conn.commit()
        return stored

    def get_claim(self, claim_id: str) -> ExecutionClaim | None:
        """Read back one ExecutionClaim by id, or ``None`` if absent.

        The ``execution_claim`` table (Task 3.1 schema) persists a single
        ``recorded_at`` timestamp column and no ``ingestion_seq`` column, so the
        read-back maps ``recorded_at`` to both ``capture_ts`` and the logical
        ``ingestion_ts`` and reports ``ingestion_seq`` as ``0``. The sequence a
        claim consumed is still globally monotonic at write time (it advances the
        shared counter); the schema simply does not store it on the claim row.
        """
        row = self._conn.execute(
            "SELECT * FROM execution_claim WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            return None
        recorded = _dt(row["recorded_at"])
        return ExecutionClaim(
            id=row["id"],
            execution_id=row["execution_id"],
            reported_status=row["reported_status"],
            detail=json.loads(row["detail_json"]),
            capture_ts=recorded,
            ingestion_seq=0,
            ingestion_ts=recorded,
        )

    # -- ToolInvocation (one per attempt) -----------------------------------

    def insert_tool_invocation(self, tli: ToolInvocation) -> ToolInvocation:
        """Persist a :class:`ToolInvocation`, stamping seq + logical ingestion_ts.

        Writes only the ``tool_invocation`` table; never converts into a claim
        or an observation.
        """
        seq = self._next_seq()
        ingestion_ts = self._clock.now()
        stored = tli.model_copy(update={"ingestion_seq": seq, "ingestion_ts": ingestion_ts})
        self._conn.execute(
            "INSERT INTO tool_invocation "
            "(id, execution_id, tool_name, attempt_number, outcome, "
            " capture_ts, ingestion_seq, ingestion_ts, audit_ts) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                stored.id,
                stored.execution_id,
                stored.tool_name,
                stored.attempt_number,
                stored.outcome,
                _iso(stored.capture_ts),
                stored.ingestion_seq,
                _iso(stored.ingestion_ts),
                _iso(stored.audit_ts) if stored.audit_ts else None,
            ),
        )
        self._conn.commit()
        return stored

    def get_tool_invocation(self, tli_id: str) -> ToolInvocation | None:
        """Read back one ToolInvocation by id, or ``None`` if absent."""
        row = self._conn.execute("SELECT * FROM tool_invocation WHERE id = ?", (tli_id,)).fetchone()
        if row is None:
            return None
        return ToolInvocation(
            id=row["id"],
            execution_id=row["execution_id"],
            tool_name=row["tool_name"],
            attempt_number=row["attempt_number"],
            outcome=row["outcome"],
            capture_ts=_dt(row["capture_ts"]),
            ingestion_seq=row["ingestion_seq"],
            ingestion_ts=_dt(row["ingestion_ts"]),
            audit_ts=_dt(row["audit_ts"]),
        )

    # -- RunManifest (insert-only) ------------------------------------------

    def insert_manifest(self, manifest: RunManifest) -> RunManifest:
        """Insert exactly one manifest per execution (insert-only).

        Raises :class:`ManifestAlreadyExistsError` if a manifest already exists
        for ``manifest.execution_id``, leaving the stored row unchanged. There
        is deliberately no update or delete counterpart to this method.
        """
        if self._manifest_exists(manifest.execution_id):
            raise ManifestAlreadyExistsError(
                f"a manifest already exists for execution {manifest.execution_id!r}; "
                "run_manifest is insert-only"
            )
        try:
            self._conn.execute(
                "INSERT INTO run_manifest "
                "(execution_id, task_identity, contract_id, contract_version, "
                " logical_input_digest, fault_config_digest, fault_seed, "
                " implementation_version_label, source_digest, change_reference, "
                " report_db_identity, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    manifest.execution_id,
                    manifest.task_identity,
                    manifest.contract_id,
                    manifest.contract_version,
                    manifest.logical_input_digest,
                    manifest.fault_config_digest,
                    manifest.fault_seed,
                    manifest.implementation_version_label,
                    manifest.source_digest,
                    manifest.change_reference,
                    manifest.report_db_identity,
                    _iso(manifest.created_at),
                ),
            )
        except sqlite3.IntegrityError as exc:
            # The PK on execution_id is the last line of defence against a
            # racing second insert; surface it as the insert-only error.
            raise ManifestAlreadyExistsError(
                f"a manifest already exists for execution {manifest.execution_id!r}; "
                "run_manifest is insert-only"
            ) from exc
        self._conn.commit()
        return manifest

    def _manifest_exists(self, execution_id: str) -> bool:
        """Return whether a manifest row already exists for ``execution_id``."""
        row = self._conn.execute(
            "SELECT 1 FROM run_manifest WHERE execution_id = ?", (execution_id,)
        ).fetchone()
        return row is not None

    def get_manifest(self, execution_id: str) -> RunManifest | None:
        """Read back the single manifest for ``execution_id``, or ``None``."""
        row = self._conn.execute(
            "SELECT * FROM run_manifest WHERE execution_id = ?", (execution_id,)
        ).fetchone()
        if row is None:
            return None
        return RunManifest(
            execution_id=row["execution_id"],
            task_identity=row["task_identity"],
            contract_id=row["contract_id"],
            contract_version=row["contract_version"],
            logical_input_digest=row["logical_input_digest"],
            fault_config_digest=row["fault_config_digest"],
            fault_seed=row["fault_seed"],
            implementation_version_label=row["implementation_version_label"],
            source_digest=row["source_digest"],
            change_reference=row["change_reference"],
            report_db_identity=row["report_db_identity"],
            created_at=_dt(row["created_at"]),
        )


__all__ = [
    "EvidenceRepository",
    "ManifestAlreadyExistsError",
]
