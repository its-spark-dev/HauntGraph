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

**Server-controlled provenance (Task 6.4).** Observations may carry a nullable
provenance tag (``producer_id``, ``source_of_truth_id``, ``snapshot_id``,
``condition_binding`` (Preflight 2; MAC label ``hg-provenance-v4``; existing dev
DBs need a clean reset),
``provenance_mac``). The generic :meth:`EvidenceRepository.insert_observation`
always stores it NULL; only the capability from
:meth:`EvidenceRepository.trusted_observation_writer` can write a valid tag. The
MAC is HMAC-SHA256 under a 32-byte server key kept in the repository-internal
``provenance_key`` table and exposed only through
:meth:`EvidenceRepository.provenance_verifier`. Honest limit: this is an
in-process/DB integrity boundary; someone with raw write access to the database
file can read the key and forge tags. Existing dev databases predating the new
``observation`` columns must be reset (initial development, no production data).

Scope note: this is Task 3.2 only. Superseded/absent retention and
evidence-gap findings (Task 3.3) and any verdict/alignment evaluation logic are
intentionally NOT implemented here.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from hauntgraph.engine.clock import RealTimeClock, VirtualClock
from hauntgraph.engine.identity import INDEPENDENT_CHECKER_SOURCE, KNOWN_PRODUCERS
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.enums import ObservationStatus
from hauntgraph.models.evidence import (
    ClaimAlignmentRecord,
    ExecutionClaim,
    Observation,
    RunManifest,
    ToolInvocation,
    VerificationFinding,
)
from hauntgraph.models.ids import new_execution_id, new_fix_id, new_retest_id
from hauntgraph.store.redaction import redact_payload
from hauntgraph.store.schema import connect, connect_memory, create_schema, enable_foreign_keys

#: Evidence tables that persist an ``ingestion_seq`` column. Used to re-seed the
#: persistent counter on open so the sequence continues across restarts. As of
#: Preflight Correction #2, ``execution_claim`` now persists its real stamped
#: ``ingestion_seq`` too, so it contributes to the restart seed like the others.
_SEQ_BEARING_TABLES = ("observation", "tool_invocation", "execution_claim")

#: Repository-internal counter table DDL. Created idempotently from the
#: repository; the schema task owns the evidence tables, the counter is a
#: repository concern and is intentionally kept out of ``schema.py``.
_COUNTER_DDL = """
CREATE TABLE IF NOT EXISTS ingestion_counter (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    seq INTEGER NOT NULL
);
"""

#: Repository-internal single-row table holding the server HMAC key used to tag
#: trusted Observations (Task 6.4). Like ``ingestion_counter`` it is a repository
#: concern, not an evidence table. The key is never returned by any read API,
#: never placed in a payload, never logged.
_PROVENANCE_KEY_DDL = """
CREATE TABLE IF NOT EXISTS provenance_key (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    key BLOB NOT NULL
);
"""

_MAC_VERSION = "hg-provenance-v4"


def _provenance_mac(
    key: bytes,
    *,
    observation_id: str,
    execution_id: str,
    condition_id: str | None,
    producer_id: str,
    source_of_truth_id: str,
    snapshot_id: str,
    condition_binding: str,
    observation_type: str,
    capture_ts: datetime,
    timestamp_trusted: bool,
    is_fixture: bool,
) -> str:
    """HMAC-SHA256 hex over a canonical, unambiguous encoding of the tag fields.

    The encoding is a JSON array (so field boundaries cannot be shifted by
    delimiter characters inside a value) prefixed with a version label.
    """
    canonical = json.dumps(
        [
            _MAC_VERSION,
            observation_id,
            execution_id,
            condition_id,
            producer_id,
            source_of_truth_id,
            snapshot_id,
            condition_binding,
            observation_type,
            _iso(capture_ts),
            bool(timestamp_trusted),
            bool(is_fixture),
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hmac.new(key, canonical.encode("ascii"), hashlib.sha256).hexdigest()


class FixtureClassificationError(Exception):
    """Raised when an Observation's explicit ``is_fixture`` conflicts with its execution.

    ``execution.is_fixture`` is the server-controlled source of truth. An
    Observation either leaves ``is_fixture`` as ``None`` (derived from the
    execution row) or supplies the SAME value. A differing value is rejected
    before any counter advance or row write, so laboratory evidence cannot be
    relabeled as real (or the reverse). Honest limit: in-process boundary only;
    raw DB write access can still edit either column and re-forge tags.
    """


class ManifestAlreadyExistsError(Exception):
    """Raised when a second RunManifest is inserted for one ``execution_id``.

    ``run_manifest`` is insert-only: exactly one manifest per execution. The
    already-stored row is left unchanged when this is raised.
    """


class ExecutionCompletionError(ValueError):
    """Raised by :meth:`EvidenceRepository.complete_execution` when the write is refused.

    Unknown execution, an ``end_ts`` before ``start_ts``, a naive ``end_ts``, or an
    execution that already carries an ``end_ts`` (a completion is written once).
    The stored row is left unchanged.
    """


class TimestamplessImportError(Exception):
    """Raised when an imported Observation has no Capture_Timestamp (R5.12).

    Task 3.3: a timestamp-less imported Observation is rejected and a
    ``untrusted_timestamp`` evidence Finding is recorded instead of storing it
    as a Recorded_Fact. The recorded Finding is attached to this exception.
    """

    def __init__(self, message: str, *, finding: VerificationFinding) -> None:
        super().__init__(message)
        self.message = message
        #: The recorded Finding documenting the missing timestamp.
        self.finding = finding


def _iso(value: datetime) -> str:
    """Serialize a timezone-aware datetime to an ISO-8601 string for storage."""
    return value.isoformat()


def _dt(value: str | None) -> datetime | None:
    """Parse a stored ISO-8601 string back into a datetime (or ``None``)."""
    if value is None:
        return None
    return datetime.fromisoformat(value)


@dataclass(frozen=True)
class ExecutionRow:
    """Read-only view of one ``execution`` row (``is_fixture`` is server-controlled)."""

    id: str
    contract_id: str
    contract_version: str
    scenario: str | None
    implementation_version_label: str | None
    change_reference: str | None
    start_ts: datetime | None
    end_ts: datetime | None
    is_fixture: bool
    clock_backing: str | None = None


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
        # cross-connection ingestion is serialised deterministically. Bounded at
        # 5 s so a contended request fails fast instead of hanging.
        self._conn.execute("PRAGMA busy_timeout = 5000")
        # Enforce FK on this connection (every repository connection, per task).
        enable_foreign_keys(self._conn)
        # Ensure the evidence schema and the repository-internal counter exist,
        # then seed the counter from the persisted max so restarts continue.
        create_schema(self._conn)
        self._ensure_counter()
        self._provenance_key = self._ensure_provenance_key()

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

    # -- transaction ownership / joining ------------------------------------

    def _begin(self) -> bool:
        """Open a write transaction unless one is already open (join it).

        Returns ``True`` when this call owns the transaction (and so must commit
        or roll back); ``False`` when it joined an outer transaction, whose owner
        commits or rolls back (exceptions simply propagate to that owner).
        """
        if self._conn.in_transaction:
            return False
        self._conn.execute("BEGIN IMMEDIATE")
        return True

    def _commit(self, owned: bool) -> None:
        if owned:
            self._conn.commit()

    def _rollback(self, owned: bool) -> None:
        if owned:
            self._conn.rollback()

    @contextmanager
    def write_transaction(self) -> Iterator[None]:
        """Run the body as ONE write transaction (``BEGIN IMMEDIATE`` ... ``COMMIT``).

        Takes SQLite's writer lock up front (waiting up to ``busy_timeout``), so
        every read-compare-append inside the body is serialised against other
        connections. The repository's write methods and
        :class:`~hauntgraph.engine.history.VerdictHistoryWriter` join it. Any
        exception rolls the whole transaction back and propagates. Re-entrant: if
        a transaction is already open, the body simply joins it.
        """
        owned = self._begin()
        try:
            yield
        except BaseException:
            self._rollback(owned)
            raise
        else:
            self._commit(owned)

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

    def _ensure_provenance_key(self) -> bytes:
        """Create (once) and load the server HMAC key for provenance tags.

        ``INSERT OR IGNORE`` makes first-writer-wins safe if two connections open
        the same database concurrently; both then read the single stored key.
        The key is held only on this repository instance (and the verifier /
        writer capabilities derived from it); no read API returns it.
        """
        self._conn.execute(_PROVENANCE_KEY_DDL)
        self._conn.execute(
            "INSERT OR IGNORE INTO provenance_key (id, key) VALUES (1, ?)",
            (secrets.token_bytes(32),),
        )
        (key,) = self._conn.execute("SELECT key FROM provenance_key WHERE id = 1").fetchone()
        return bytes(key)

    def _persisted_max_seq(self) -> int:
        """Return the greatest ``ingestion_seq`` persisted across all tables."""
        best = 0
        for table in _SEQ_BEARING_TABLES:
            (value,) = self._conn.execute(
                f"SELECT COALESCE(MAX(ingestion_seq), 0) FROM {table}"  # noqa: S608
            ).fetchone()
            best = max(best, int(value))
        return best

    def _allocate_seq_in_tx(self) -> int:
        """Allocate the next ingestion seq *inside an already-open transaction*.

        Preflight Correction #1: the caller MUST have already issued
        ``BEGIN IMMEDIATE`` so that the counter increment AND the evidence-row
        INSERT commit together as one atomic unit. This method only runs the
        ``UPDATE ... RETURNING`` — it does NOT begin or commit a transaction. If
        the surrounding transaction rolls back, this increment is undone with
        it, so a failed insert never publishes a committed seq that no row
        backs (no gap a later as-of query could mis-handle).
        """
        cur = self._conn.execute(
            "UPDATE ingestion_counter SET seq = seq + 1 WHERE id = 1 RETURNING seq"
        )
        (seq,) = cur.fetchone()
        return int(seq)

    # -- Observation (independent capture) ----------------------------------

    def insert_observation(self, obs: Observation) -> Observation:
        """Persist an :class:`Observation`, stamping seq + logical ingestion_ts.

        This is the generic path any caller may use. Task 6.4: it NEVER stores
        trusted provenance. Any caller-supplied ``producer_id`` /
        ``source_of_truth_id`` / ``snapshot_id`` / ``provenance_mac`` is
        discarded (stored NULL), so a client cannot mint a trusted tag. Only
        :meth:`trusted_observation_writer` can.

        Returns a copy carrying the assigned ``ingestion_seq`` and
        ``ingestion_ts`` (logical, from the injected clock).
        """
        return self._insert_observation_row(obs, snapshot=None)

    def _insert_observation_row(
        self, obs: Observation, *, snapshot: tuple[str, str, str, str] | None
    ) -> Observation:
        """Insert one observation; ``snapshot`` = (producer, source_of_truth, snapshot, binding).

        ``snapshot`` is supplied only by :class:`TrustedObservationWriter`. When
        ``None`` the provenance columns are forced to NULL regardless of what
        ``obs`` carries.
        """
        ingestion_ts = self._clock.now()
        payload = redact_payload(obs.payload, obs.observation_type)
        # Preflight Correction #1: allocate the seq AND insert the row in ONE
        # BEGIN IMMEDIATE transaction so both commit atomically. On any failure
        # we roll back, undoing the counter increment together with the (never
        # committed) row — a failed insert publishes NEITHER.
        owned = self._begin()
        try:
            # Fixture classification is derived from / validated against the
            # server-controlled execution row BEFORE the seq is allocated, so a
            # rejection leaves the counter untouched (and rollback undoes the tx).
            is_fixture = self._resolve_is_fixture(obs)
            seq = self._allocate_seq_in_tx()
            tag: dict[str, str | None] = {
                "producer_id": None,
                "source_of_truth_id": None,
                "snapshot_id": None,
                "condition_binding": None,
                "provenance_mac": None,
            }
            if snapshot is not None:
                producer_id, source_of_truth_id, snapshot_id, condition_binding = snapshot
                tag = {
                    "producer_id": producer_id,
                    "source_of_truth_id": source_of_truth_id,
                    "snapshot_id": snapshot_id,
                    "condition_binding": condition_binding,
                    "provenance_mac": _provenance_mac(
                        self._provenance_key,
                        observation_id=obs.id,
                        execution_id=obs.execution_id,
                        condition_id=obs.condition_id,
                        producer_id=producer_id,
                        source_of_truth_id=source_of_truth_id,
                        snapshot_id=snapshot_id,
                        condition_binding=condition_binding,
                        observation_type=obs.observation_type,
                        capture_ts=obs.capture_ts,
                        timestamp_trusted=obs.timestamp_trusted,
                        is_fixture=is_fixture,
                    ),
                }
            stored = obs.model_copy(
                update={
                    "is_fixture": is_fixture,
                    "ingestion_seq": seq,
                    "ingestion_ts": ingestion_ts,
                    "payload": payload,
                    **tag,
                }
            )
            self._conn.execute(
                "INSERT INTO observation "
                "(id, execution_id, condition_id, source, observation_type, "
                " capture_ts, ingestion_seq, ingestion_ts, audit_ts, is_fixture, "
                " timestamp_trusted, classification, status, superseded_at_seq, payload_json, "
                " producer_id, source_of_truth_id, snapshot_id, condition_binding, provenance_mac) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                    None,
                    json.dumps(stored.payload),
                    stored.producer_id,
                    stored.source_of_truth_id,
                    stored.snapshot_id,
                    stored.condition_binding,
                    stored.provenance_mac,
                ),
            )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        return stored

    def _resolve_is_fixture(self, obs: Observation) -> bool:
        """Return the bool to store for ``obs.is_fixture`` (call inside the write tx).

        Reads ``execution.is_fixture`` for ``obs.execution_id``. ``None`` on the
        observation => the execution's value. An explicit value must match.
        If the execution does not exist the explicit value (or False) is used and
        the INSERT then fails on the foreign key as before.

        Who sets ``execution.is_fixture``: :meth:`insert_execution` (Task 10.1)
        sets it once at creation, or test code seeds it; this class
        otherwise only READS it, and exposes no method that updates ``execution.is_fixture``
        or ``observation.is_fixture`` (``supersede_observation`` touches only
        ``status``/``superseded_at_seq``).
        """
        row = self._conn.execute(
            "SELECT is_fixture FROM execution WHERE id = ?", (obs.execution_id,)
        ).fetchone()
        if row is None:
            return bool(obs.is_fixture)
        exec_value = bool(row["is_fixture"])
        if obs.is_fixture is None:
            return exec_value
        if not isinstance(obs.is_fixture, bool) or obs.is_fixture != exec_value:
            raise FixtureClassificationError(
                f"observation is_fixture={obs.is_fixture!r} conflicts with "
                f"execution {obs.execution_id!r} is_fixture={exec_value!r}"
            )
        return exec_value

    def trusted_observation_writer(
        self, producer: str = INDEPENDENT_CHECKER_SOURCE
    ) -> TrustedObservationWriter:
        """Return the narrow capability that can write a valid provenance tag.

        Held by the :class:`~hauntgraph.faultlab.checker.IndependentChecker`. It
        is the only path that stamps ``producer_id`` and computes the MAC.
        """
        return TrustedObservationWriter(self, producer)

    def provenance_verifier(self) -> ProvenanceVerifier:
        """Return a verifier bound to this store's server key (key stays inside)."""
        return ProvenanceVerifier(self._provenance_key)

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
            producer_id=row["producer_id"],
            source_of_truth_id=row["source_of_truth_id"],
            snapshot_id=row["snapshot_id"],
            condition_binding=row["condition_binding"],
            provenance_mac=row["provenance_mac"],
        )

    # -- Task 3.3: supersession with historical as-of integrity --------------

    def committed_seq_cutoff(self) -> int:
        """Return the highest COMMITTED ingestion sequence number ever allocated.

        This is the as-of boundary a verdict evaluation uses (Task 4.2 helper).
        It reads the ``ingestion_counter`` value, which also covers supersession
        boundaries (allocated from the same counter), so an as-of query at the
        current cutoff sees a just-committed supersession. Every allocation
        commits atomically with its evidence row or its supersession update
        (Preflight Correction #1), and a rolled-back transaction undoes the
        increment, so every seq ``<= cutoff`` is backed by a committed change
        and a failed write never advances the value.
        """
        (seq,) = self._conn.execute("SELECT seq FROM ingestion_counter WHERE id = 1").fetchone()
        return int(seq)

    def supersede_observation(
        self,
        observation_id: str,
        *,
        new_status: ObservationStatus = "superseded",
    ) -> int:
        """Mark an Observation superseded/absent, recording the as-of boundary.

        Task 3.3 (historical as-of integrity): rather than overwrite ``status``
        in place (which would rewrite what an EARLIER as-of evaluation observes),
        this allocates a fresh ingestion_seq boundary — the point at which the
        transition becomes visible — and records it in ``superseded_at_seq``. The
        ORIGINAL row and its ORIGINAL ``ingestion_seq`` are preserved untouched.

        The row's effective status AS OF a cutoff ``C`` is then: original
        ``active`` if ``superseded_at_seq IS NULL OR superseded_at_seq > C``,
        else ``new_status``. So an as-of query at a cutoff BEFORE the transition
        still sees the row as active, and at/after it sees it as
        superseded/absent. Returns the allocated boundary seq.

        The ``status`` column is also set to ``new_status`` so a plain
        (non-as-of) read reflects the current lifecycle state, but the
        historical reconstruction relies solely on ``superseded_at_seq``.
        """
        if new_status == "active":
            raise ValueError("supersede_observation requires 'superseded' or 'absent'")
        owned = self._begin()
        try:
            row = self._conn.execute(
                "SELECT superseded_at_seq FROM observation WHERE id = ?",
                (observation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"no observation {observation_id!r}")
            if row["superseded_at_seq"] is not None:
                raise ValueError(f"observation {observation_id!r} already superseded")
            boundary = self._allocate_seq_in_tx()
            self._conn.execute(
                "UPDATE observation SET status = ?, superseded_at_seq = ? WHERE id = ?",
                (new_status, boundary, observation_id),
            )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        return boundary

    def observation_status_as_of(self, observation_id: str, seq_cutoff: int) -> ObservationStatus:
        """Return an Observation's EFFECTIVE status as of ``seq_cutoff``.

        Reconstructs the status that was in effect at the given ingestion cutoff
        from the retained ``superseded_at_seq`` marker (Task 3.3). A row whose
        transition boundary is greater than ``seq_cutoff`` (or NULL) is still
        ``active`` as of that cutoff; otherwise it is the recorded terminal
        status.
        """
        row = self._conn.execute(
            "SELECT status, superseded_at_seq FROM observation WHERE id = ?",
            (observation_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"no observation {observation_id!r}")
        boundary = row["superseded_at_seq"]
        if boundary is None or boundary > seq_cutoff:
            return "active"
        return row["status"]

    def insert_finding(self, finding: VerificationFinding) -> VerificationFinding:
        """Persist a :class:`VerificationFinding` and its observation join rows.

        An evidence-gap finding references ZERO observations, so the
        ``finding_observation`` join may stay empty (Task 3.3). Writes the
        finding and any links atomically.
        """
        recorded_at = self._clock.now()
        owned = self._begin()
        try:
            self._conn.execute(
                "INSERT INTO verification_finding "
                "(id, execution_id, condition_id, kind, classification, note, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    finding.id,
                    finding.execution_id,
                    finding.condition_id,
                    finding.kind,
                    finding.classification,
                    finding.note,
                    _iso(recorded_at),
                ),
            )
            for observation_id in finding.observation_ids:
                self._conn.execute(
                    "INSERT INTO finding_observation (finding_id, observation_id) " "VALUES (?, ?)",
                    (finding.id, observation_id),
                )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        return finding

    def get_finding(self, finding_id: str) -> VerificationFinding | None:
        """Read back one VerificationFinding by id, or ``None`` if absent.

        ``observation_ids`` are returned in insertion order (possibly empty).
        """
        row = self._conn.execute(
            "SELECT * FROM verification_finding WHERE id = ?", (finding_id,)
        ).fetchone()
        if row is None:
            return None
        links = self._conn.execute(
            "SELECT observation_id FROM finding_observation WHERE finding_id = ? ORDER BY rowid",
            (finding_id,),
        ).fetchall()
        return VerificationFinding(
            id=row["id"],
            execution_id=row["execution_id"],
            condition_id=row["condition_id"],
            observation_ids=[link["observation_id"] for link in links],
            kind=row["kind"],
            classification=row["classification"],
            note=row["note"],
        )

    # -- Execution creation + read helpers (Task 10.1) ----------------------
    def insert_execution(
        self,
        contract_id: str,
        contract_version: str,
        scenario: str,
        implementation_version_label: str,
        is_fixture: bool,
        start_ts: datetime,
        end_ts: datetime | None = None,
        change_reference: str | None = None,
        clock_backing: Literal["manual", "accelerated", "real_time"] | None = None,
    ) -> str:
        """Create one ``execution`` row and return its stable ``exe_<ulid>`` id.

        ``is_fixture`` is the SERVER-CONTROLLED fixture classification that
        every Observation of the execution derives from. It is set only here;
        the repository has no method that updates it afterwards. The contract
        must exist with exactly ``contract_version``. ``clock_backing`` is set by the
        orchestration from the clock instance it built; it is display metadata only
        (not in the manifest, digests or MAC, never a verdict input).
        """
        if not isinstance(is_fixture, bool):
            raise TypeError("is_fixture must be a bool")
        found = self._conn.execute(
            "SELECT 1 FROM outcome_contract WHERE id = ? AND version = ?",
            (contract_id, contract_version),
        ).fetchone()
        if found is None:
            raise ValueError(
                f"contract {contract_id!r} with version {contract_version!r} is not stored"
            )
        execution_id = new_execution_id()
        owned = self._begin()
        try:
            self._conn.execute(
                "INSERT INTO execution (id, contract_id, contract_version, scenario, "
                "implementation_version_label, change_reference, start_ts, end_ts, is_fixture, "
                "clock_backing) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    execution_id,
                    contract_id,
                    contract_version,
                    scenario,
                    implementation_version_label,
                    change_reference,
                    _iso(start_ts),
                    _iso(end_ts) if end_ts else None,
                    1 if is_fixture else 0,
                    clock_backing,
                ),
            )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        return execution_id

    def complete_execution(self, execution_id: str, end_ts: datetime) -> ExecutionRow:
        """Record the genuine logical completion time of a still-open execution (Task 13.4).

        This is the ONLY mutation of an ``execution`` row. It is a single guarded
        write (``UPDATE ... SET end_ts = ? WHERE id = ? AND end_ts IS NULL``) that
        sets one previously NULL column once. It is rejected (nothing changes) when
        the execution is unknown, ``end_ts`` is naive or precedes ``start_ts``, or
        ``end_ts`` is already set. ``end_ts`` must be the run clock's time when the
        agent's run returned, never an evaluation/checker time. Nothing else in the
        row (``is_fixture``, ``start_ts``, labels) is touched, and no provenance MAC
        covers ``execution.end_ts`` (the MAC covers Observation fields only). It joins
        an open :meth:`write_transaction`, so it commits or rolls back with the rest
        of the run's evidence.
        """
        if end_ts.tzinfo is None or end_ts.utcoffset() is None:
            raise ExecutionCompletionError("end_ts must be timezone-aware")
        owned = self._begin()
        try:
            row = self._conn.execute(
                "SELECT start_ts, end_ts FROM execution WHERE id = ?", (execution_id,)
            ).fetchone()
            if row is None:
                raise ExecutionCompletionError(f"execution {execution_id!r} is not stored")
            if row["end_ts"] is not None:
                raise ExecutionCompletionError(f"execution {execution_id!r} is already completed")
            start = _dt(row["start_ts"])
            if start is not None and end_ts < start:
                raise ExecutionCompletionError("end_ts must not precede start_ts")
            cur = self._conn.execute(
                "UPDATE execution SET end_ts = ? WHERE id = ? AND end_ts IS NULL",
                (_iso(end_ts), execution_id),
            )
            if cur.rowcount != 1:  # pragma: no cover - guarded by the read above in one txn
                raise ExecutionCompletionError(f"execution {execution_id!r} is already completed")
            self._commit(owned)
        except BaseException:
            self._rollback(owned)
            raise
        completed = self.get_execution(execution_id)
        assert completed is not None
        return completed

    def get_execution(self, execution_id: str) -> ExecutionRow | None:
        """Read back one execution row, or ``None`` if absent."""
        row = self._conn.execute("SELECT * FROM execution WHERE id = ?", (execution_id,)).fetchone()
        if row is None:
            return None
        return ExecutionRow(
            id=row["id"],
            contract_id=row["contract_id"],
            contract_version=row["contract_version"],
            scenario=row["scenario"],
            implementation_version_label=row["implementation_version_label"],
            change_reference=row["change_reference"],
            start_ts=_dt(row["start_ts"]),
            end_ts=_dt(row["end_ts"]),
            is_fixture=bool(row["is_fixture"]),
            clock_backing=row["clock_backing"],
        )

    # -- Contract read helpers (Task 12.1; read-only) ------------------------
    def get_contract(self, contract_id: str) -> OutcomeContract | None:
        """Read back one stored contract with its conditions, or ``None``."""
        row = self._conn.execute(
            "SELECT id, name, version FROM outcome_contract WHERE id = ?", (contract_id,)
        ).fetchone()
        if row is None:
            return None
        rows = self._conn.execute(
            "SELECT id, observable_source, predicate_json, observation_window_ms, required "
            "FROM contract_condition WHERE contract_id = ? ORDER BY rowid",
            (contract_id,),
        ).fetchall()
        conditions = [
            ContractCondition(
                id=r["id"],
                observable_source=r["observable_source"],
                predicate=Predicate(**json.loads(r["predicate_json"])),
                observation_window_ms=r["observation_window_ms"],
                required=bool(r["required"]),
            )
            for r in rows
        ]
        return OutcomeContract(
            id=row["id"], name=row["name"], version=row["version"], conditions=conditions
        )

    def list_contracts(self, name: str | None = None) -> list[OutcomeContract]:
        """All stored contracts (optionally only those named exactly ``name``), oldest first."""
        if name is None:
            rows = self._conn.execute("SELECT id FROM outcome_contract ORDER BY rowid").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT id FROM outcome_contract WHERE name = ? ORDER BY rowid", (name,)
            ).fetchall()
        return [c for r in rows if (c := self.get_contract(r["id"])) is not None]

    def _ids_for(self, table: str, execution_id: str, order_by: str) -> list[str]:
        # ``table`` / ``order_by`` are internal constants, never caller input.
        rows = self._conn.execute(
            f"SELECT id FROM {table} WHERE execution_id = ? ORDER BY {order_by}",  # noqa: S608
            (execution_id,),
        ).fetchall()
        return [r["id"] for r in rows]

    def list_observations(self, execution_id: str) -> list[Observation]:
        """All observations of an execution, oldest ingestion first."""
        ids = self._ids_for("observation", execution_id, "ingestion_seq, id")
        return [o for i in ids if (o := self.get_observation(i)) is not None]

    def list_claims(self, execution_id: str) -> list[ExecutionClaim]:
        """All claims of an execution, oldest ingestion first."""
        ids = self._ids_for("execution_claim", execution_id, "ingestion_seq, id")
        return [c for i in ids if (c := self.get_claim(i)) is not None]

    def list_tool_invocations(self, execution_id: str) -> list[ToolInvocation]:
        """All tool invocations of an execution, by attempt number."""
        ids = self._ids_for("tool_invocation", execution_id, "attempt_number, ingestion_seq, id")
        return [t for i in ids if (t := self.get_tool_invocation(i)) is not None]

    def list_findings(self, execution_id: str) -> list[VerificationFinding]:
        """All findings of an execution, in insertion order."""
        ids = self._ids_for("verification_finding", execution_id, "rowid")
        return [f for i in ids if (f := self.get_finding(i)) is not None]

    def list_alignments(self, execution_id: str) -> list[ClaimAlignmentRecord]:
        """The append-only claim-alignment history of an execution (insertion order)."""
        rows = self._conn.execute(
            "SELECT id, execution_id, alignment, recorded_at FROM claim_alignment "
            "WHERE execution_id = ? ORDER BY rowid",
            (execution_id,),
        ).fetchall()
        return [
            ClaimAlignmentRecord(
                id=r["id"],
                execution_id=r["execution_id"],
                alignment=r["alignment"],
                recorded_at=_dt(r["recorded_at"]),
            )
            for r in rows
        ]

    def find_equivalent_finding(self, finding: VerificationFinding) -> VerificationFinding | None:
        """Return the stored finding with the same natural key as ``finding``, if any.

        Natural key: ``(execution_id, kind, condition_id, note, sorted observation ids)``.
        """
        rows = self._conn.execute(
            "SELECT id FROM verification_finding WHERE execution_id = ? AND kind = ? "
            "AND condition_id IS ? AND note = ? ORDER BY rowid",
            (finding.execution_id, finding.kind, finding.condition_id, finding.note),
        ).fetchall()
        wanted = sorted(finding.observation_ids)
        for row in rows:
            stored = self.get_finding(row["id"])
            if stored is not None and sorted(stored.observation_ids) == wanted:
                return stored
        return None

    def insert_finding_once(self, finding: VerificationFinding) -> VerificationFinding:
        """Idempotent :meth:`insert_finding` on the natural key.

        Returns the already-stored finding (with its ORIGINAL id) when an
        equivalent one exists; otherwise inserts ``finding``.
        """
        with self.write_transaction():
            existing = self.find_equivalent_finding(finding)
            return existing if existing is not None else self.insert_finding(finding)

    def record_evidence_gap_finding(
        self, execution_id: str, condition_id: str, *, note: str = ""
    ) -> VerificationFinding:
        """Record an evidence-gap Finding referencing ZERO observations (Task 3.3).

        The Finding references the unmet ``condition_id`` and carries an empty
        ``observation_ids`` list — the gap is precisely the absence of any
        Observation. Classified ``Unknown`` per the design's evidence-gap rule.
        """
        finding = VerificationFinding(
            execution_id=execution_id,
            condition_id=condition_id,
            observation_ids=[],
            kind="evidence_gap",
            classification="Unknown",
            note=note or f"no observation for condition {condition_id}",
        )
        return self.insert_finding(finding)

    def ingest_imported_observation(self, obs: Observation) -> Observation:
        """Ingest an imported Observation, rejecting a timestamp-less one (R5.12).

        Task 3.3: an imported Observation with no Capture_Timestamp is rejected
        and an ``untrusted_timestamp`` Finding is recorded (it is NOT stored as a
        Recorded_Fact). A rejection raises :class:`TimestamplessImportError`
        carrying the recorded Finding. A well-formed Observation is inserted
        normally via :meth:`insert_observation`.

        ``capture_ts`` is required by the model, so a caller signals "no
        timestamp" by passing a sentinel: ``timestamp_trusted=False`` together
        with no payload capture marker. To keep the trust boundary explicit this
        method rejects any Observation whose ``capture_ts`` is ``None`` when
        hydrated past the model, or whose ``timestamp_trusted`` is ``False`` with
        a ``payload`` flag ``imported_without_timestamp``.
        """
        missing_ts = getattr(obs, "capture_ts", None) is None or bool(
            obs.payload.get("imported_without_timestamp")
        )
        if missing_ts:
            finding = self.record_evidence_gap_finding(
                obs.execution_id,
                obs.condition_id or "",
                note="imported Observation rejected: missing Capture_Timestamp",
            )
            # Re-point the finding kind to untrusted_timestamp for this case.
            self._conn.execute(
                "UPDATE verification_finding SET kind = ?, condition_id = ? WHERE id = ?",
                ("untrusted_timestamp", obs.condition_id, finding.id),
            )
            rejected = finding.model_copy(
                update={"kind": "untrusted_timestamp", "condition_id": obs.condition_id}
            )
            raise TimestamplessImportError(
                "imported Observation has no Capture_Timestamp; rejected (R5.12)",
                finding=rejected,
            )
        return self.insert_observation(obs)

    # -- ExecutionClaim (self-report) ---------------------------------------

    def insert_claim(self, claim: ExecutionClaim) -> ExecutionClaim:
        """Persist an :class:`ExecutionClaim`, stamping seq + logical ingestion_ts.

        A claim is strictly separate from an Observation: this path only ever
        writes the ``execution_claim`` table.
        """
        ingestion_ts = self._clock.now()
        detail = redact_payload(claim.detail, "claim")
        # Preflight Correction #1 + #2a: allocate the seq and insert the claim
        # row atomically, and PERSIST the real stamped ingestion_seq (+ logical
        # ingestion_ts, capture_ts, display-only audit_ts) so a reloaded claim
        # reports its ACTUAL ingestion_seq, never a synthetic 0.
        owned = self._begin()
        try:
            seq = self._allocate_seq_in_tx()
            stored = claim.model_copy(
                update={
                    "ingestion_seq": seq,
                    "ingestion_ts": ingestion_ts,
                    "detail": detail,
                }
            )
            self._conn.execute(
                "INSERT INTO execution_claim "
                "(id, execution_id, reported_status, detail_json, "
                " capture_ts, ingestion_seq, ingestion_ts, audit_ts, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    stored.id,
                    stored.execution_id,
                    stored.reported_status,
                    json.dumps(stored.detail),
                    _iso(stored.capture_ts),
                    stored.ingestion_seq,
                    _iso(stored.ingestion_ts),
                    _iso(stored.audit_ts) if stored.audit_ts else None,
                    _iso(stored.ingestion_ts),
                ),
            )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        return stored

    def get_claim(self, claim_id: str) -> ExecutionClaim | None:
        """Read back one ExecutionClaim by id, or ``None`` if absent.

        Preflight Correction #2a: the ``execution_claim`` table now persists the
        claim's real stamped ``ingestion_seq``, logical ``ingestion_ts``,
        ``capture_ts`` and display-only ``audit_ts``, so a reloaded claim
        reports its ACTUAL ingestion_seq (never a synthetic ``0``).
        """
        row = self._conn.execute(
            "SELECT * FROM execution_claim WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            return None
        return ExecutionClaim(
            id=row["id"],
            execution_id=row["execution_id"],
            reported_status=row["reported_status"],
            detail=json.loads(row["detail_json"]),
            capture_ts=_dt(row["capture_ts"]),
            ingestion_seq=row["ingestion_seq"],
            ingestion_ts=_dt(row["ingestion_ts"]),
            audit_ts=_dt(row["audit_ts"]),
        )

    # -- ToolInvocation (one per attempt) -----------------------------------

    def insert_tool_invocation(self, tli: ToolInvocation) -> ToolInvocation:
        """Persist a :class:`ToolInvocation`, stamping seq + logical ingestion_ts.

        Writes only the ``tool_invocation`` table; never converts into a claim
        or an observation.
        """
        ingestion_ts = self._clock.now()
        # Preflight Correction #1: atomic allocate-seq + insert in one tx.
        owned = self._begin()
        try:
            seq = self._allocate_seq_in_tx()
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
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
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

    # -- Fix / Retest (append-only, Task 13.3) -----------------------------
    def insert_fix_retest(
        self,
        *,
        execution_before_id: str,
        execution_after_id: str,
        change_reference: str,
        change_reference_kind: str,
        fix_evidence_status: str,
        equivalence_ok: bool,
        proof_requested: bool,
    ) -> StoredFixRetest:
        """Persist one ``fix`` row and its ``retest`` row atomically."""
        fix_id, retest_id = new_fix_id(), new_retest_id()
        owned = self._begin()
        try:
            self._conn.execute(
                "INSERT INTO fix (id, execution_before_id, change_reference, "
                "change_reference_kind, fix_evidence_status) VALUES (?, ?, ?, ?, ?)",
                (
                    fix_id,
                    execution_before_id,
                    change_reference,
                    change_reference_kind,
                    fix_evidence_status,
                ),
            )
            self._conn.execute(
                "INSERT INTO retest (id, fix_id, execution_after_id, equivalence_ok, "
                "proof_requested) VALUES (?, ?, ?, ?, ?)",
                (retest_id, fix_id, execution_after_id, int(equivalence_ok), int(proof_requested)),
            )
            self._commit(owned)
        except Exception:
            self._rollback(owned)
            raise
        found = self.get_fix_retest(retest_id)
        assert found is not None
        return found

    def get_fix_retest(self, retest_id: str) -> StoredFixRetest | None:
        row = self._conn.execute(
            "SELECT r.id AS retest_id, r.fix_id, r.execution_after_id, r.equivalence_ok, "
            "r.proof_requested, f.execution_before_id, f.change_reference, "
            "f.change_reference_kind, f.fix_evidence_status "
            "FROM retest r JOIN fix f ON f.id = r.fix_id WHERE r.id = ?",
            (retest_id,),
        ).fetchone()
        if row is None:
            return None
        return StoredFixRetest(
            retest_id=row["retest_id"],
            fix_id=row["fix_id"],
            execution_before_id=row["execution_before_id"],
            execution_after_id=row["execution_after_id"],
            change_reference=row["change_reference"],
            change_reference_kind=row["change_reference_kind"],
            fix_evidence_status=row["fix_evidence_status"],
            equivalence_ok=bool(row["equivalence_ok"]),
            proof_requested=bool(row["proof_requested"]),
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
                "(execution_id, id, task_identity, contract_id, contract_version, "
                " logical_input_digest, fault_config_digest, fault_seed, "
                " implementation_version_label, source_digest, change_reference, "
                " report_db_identity, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    manifest.execution_id,
                    manifest.id,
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
            # Only a genuine duplicate is "already exists". Any other integrity
            # failure (e.g. a foreign key to an unknown execution) is re-raised
            # unchanged. The PK on execution_id is the last line of defence
            # against a racing second insert, so re-check for the row here.
            if self._manifest_exists(manifest.execution_id):
                raise ManifestAlreadyExistsError(
                    f"a manifest already exists for execution {manifest.execution_id!r}; "
                    "run_manifest is insert-only"
                ) from exc
            raise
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
            id=row["id"],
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


@dataclass(frozen=True)
class StoredFixRetest:
    """A persisted Fix + Retest pair (the ``rtt_`` id is the public handle)."""

    retest_id: str
    fix_id: str
    execution_before_id: str
    execution_after_id: str
    change_reference: str
    change_reference_kind: str
    fix_evidence_status: str
    equivalence_ok: bool
    proof_requested: bool


class TrustedObservationWriter:
    """Capability to insert checker Observations carrying a valid provenance tag.

    Obtained from :meth:`EvidenceRepository.trusted_observation_writer`. It
    stamps ``producer_id`` itself (callers cannot choose it) and computes the
    MAC with the repository's server key. This is a server-side integrity
    boundary inside the process: code that can call this method is trusted code.
    It does not defend against someone with raw write access to the database
    (who can read the key table) or arbitrary code execution in the process.
    """

    def __init__(
        self, repo: EvidenceRepository, producer: str = INDEPENDENT_CHECKER_SOURCE
    ) -> None:
        if producer not in KNOWN_PRODUCERS:
            raise ValueError(f"unknown trusted producer {producer!r}")
        self._repo = repo
        self._producer = producer

    def insert_checker_observation(
        self,
        obs: Observation,
        *,
        source_of_truth_id: str,
        snapshot_id: str,
        condition_binding: str,
    ) -> Observation:
        """Insert ``obs`` as the independent checker, tagged with the given identity.

        ``source_of_truth_id`` is the run-scoped report DB identity and
        ``snapshot_id`` the digest of the committed state the checker read.
        Any provenance fields already on ``obs`` are ignored. ``source`` is
        re-stamped to this writer's (enumerated) producer.
        """
        if not source_of_truth_id or not snapshot_id or not condition_binding:
            raise ValueError("source_of_truth_id, snapshot_id and condition_binding are required")
        stamped = obs.model_copy(update={"source": self._producer})
        return self._repo._insert_observation_row(
            stamped,
            snapshot=(
                self._producer,
                source_of_truth_id,
                snapshot_id,
                condition_binding,
            ),
        )


class ProvenanceVerifier:
    """Verifies an Observation's provenance MAC against the server key.

    The key is held privately; there is no accessor. ``verify`` is False for
    missing/partial tags, a wrong key, or any change to a MAC-covered field.
    """

    def __init__(self, key: bytes) -> None:
        self._key = key

    def verify(self, observation: Observation) -> bool:
        """Return True iff the observation carries a valid, complete tag."""
        producer_id = observation.producer_id
        source_of_truth_id = observation.source_of_truth_id
        snapshot_id = observation.snapshot_id
        condition_binding = observation.condition_binding
        mac = observation.provenance_mac
        if not (producer_id and source_of_truth_id and snapshot_id and condition_binding and mac):
            return False
        if not isinstance(observation.is_fixture, bool):
            return False  # fail closed: None / non-bool is never verifiable
        expected = _provenance_mac(
            self._key,
            observation_id=observation.id,
            execution_id=observation.execution_id,
            condition_id=observation.condition_id,
            producer_id=producer_id,
            source_of_truth_id=source_of_truth_id,
            snapshot_id=snapshot_id,
            condition_binding=condition_binding,
            observation_type=observation.observation_type,
            capture_ts=observation.capture_ts,
            timestamp_trusted=observation.timestamp_trusted,
            is_fixture=observation.is_fixture,
        )
        return hmac.compare_digest(expected.encode(), mac.encode())


__all__ = [
    "EvidenceRepository",
    "ExecutionCompletionError",
    "ExecutionRow",
    "FixtureClassificationError",
    "StoredFixRetest",
    "ManifestAlreadyExistsError",
    "ProvenanceVerifier",
    "TimestamplessImportError",
    "TrustedObservationWriter",
]
