"""Per-run isolated report DB lifecycle (Task 9.1).

The flagship Phantom_Success scenario runs an agent against a **report store**
that must be fully isolated from any production or shared Evidence_Store and
from the network. This module owns that isolation boundary: every run gets its
OWN file-backed SQLite report database living under the system temp directory
at::

    {system_temp_dir}/hauntgraph/reports/{run_uuid}.sqlite3

where ``run_uuid`` is a fresh UUIDv4 minted per run. The identity (``run_uuid``
and the file path) is captured on the object so the Scenario_Runner can record
it in ``RunManifest.report_db_identity`` later (Task 9.2+). The file is created
at run start and removed on teardown after the run's evidence has been captured.

**Isolation guarantees (structural, not advisory).**

* Each run gets a DISTINCT ``run_uuid`` and therefore a distinct file — two
  runs never share a report DB.
* The path is always derived from the OS temp dir, never from the repository
  working tree, so no report artifact is ever left under version control.
* Nothing here reads or writes any production store, any shared store, or the
  network. The only resource touched is the run's own SQLite file.

**File-backed, not ``:memory:``.** The design requires a file-backed DB for the
flagship precisely so the independent checker (Task 9.3) can open a *separate*
connection and read committed state. This module therefore always materializes
a real file.

Scope note: this is Task 9.1 only — the isolated report DB lifecycle plus a
basic connection and a minimal ``report`` table the Phantom_Success workflow
will write to. The seeded transient-fault tool execution (9.2), the independent
committed-read checker (9.3), and the buggy/corrected scenario logic (9.4) are
NOT implemented here.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType

# The fixed sub-tree under the system temp dir that holds all run report DBs.
# Keeping every run file under one directory makes the isolation boundary easy
# to reason about and to sweep, while the per-run UUID keeps files distinct.
_REPORTS_SUBDIR = ("hauntgraph", "reports")

#: Optional operator/test override of the report root (must be an absolute path). Unset in
#: production, so the default ``<tmp>/hauntgraph/reports`` applies. The test suite points each
#: pytest session at its own private root so concurrent sessions never share one directory.
ENV_REPORTS_ROOT = "HAUNTGRAPH_REPORTS_ROOT"


def reports_root() -> Path:
    """Return the directory that holds per-run report DB files.

    Always rooted at the OS temp directory (never the repository working tree)
    so report artifacts cannot be accidentally committed. ``HAUNTGRAPH_REPORTS_ROOT``
    (absolute path) overrides it; a relative value is ignored.
    """
    override = os.environ.get(ENV_REPORTS_ROOT)
    if override and Path(override).is_absolute():
        return Path(override)
    return Path(tempfile.gettempdir()).joinpath(*_REPORTS_SUBDIR)


def report_db_path(run_uuid: str) -> Path:
    """Return the file path for the report DB identified by ``run_uuid``."""
    return reports_root() / f"{run_uuid}.sqlite3"


# Minimal report-store schema. The Phantom_Success tool execution (9.2) writes a
# report row inside an explicit transaction; this is deliberately the smallest
# table that supports create/write/read-back. Richer columns are not added here
# because later tasks own the tool-execution and checker semantics.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS report (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


@dataclass
class RunReportDB:
    """Lifecycle handle for one run's isolated SQLite report database.

    The object records its own identity (``run_uuid`` + ``path``) so the
    Scenario_Runner can later stamp it onto ``RunManifest.report_db_identity``.
    It is a context manager: entering creates the file and schema, exiting tears
    it down. ``report_db_identity`` returns the ``run_uuid`` that the manifest
    stores.

    A single owned connection is exposed via :meth:`connect` for convenience.
    The independent checker (Task 9.3) deliberately opens its OWN separate
    connection to the same :attr:`path`; this handle never forces callers to
    share a connection, which is what makes cross-connection committed reads
    possible.
    """

    run_uuid: str
    path: Path
    _owned_conn: sqlite3.Connection | None = field(default=None, repr=False)

    @classmethod
    def create(cls, run_uuid: str | None = None) -> RunReportDB:
        """Create a fresh, isolated report DB for a run and return its handle.

        A new ``run_uuid`` is minted when none is supplied, guaranteeing a
        distinct file per run. The reports directory is created if needed, the
        SQLite file is materialized, and the minimal schema is applied.
        """
        resolved_uuid = run_uuid or str(uuid.uuid4())
        path = report_db_path(resolved_uuid)
        path.parent.mkdir(parents=True, exist_ok=True)
        db = cls(run_uuid=resolved_uuid, path=path)
        # Materialize the file and apply the schema via a short-lived connection
        # so the file exists even before any caller opens its own connection.
        with sqlite3.connect(db.path) as conn:
            conn.executescript(_SCHEMA)
            conn.commit()
        return db

    @property
    def report_db_identity(self) -> str:
        """Return the identity recorded in ``RunManifest.report_db_identity``.

        The manifest stores the ``run_uuid`` (not the full path); the path is
        always derivable from it via :func:`report_db_path`.
        """
        return self.run_uuid

    def connect(self) -> sqlite3.Connection:
        """Return this handle's owned connection, opening it on first use.

        Provided for convenience for the writer side. Readers that must observe
        committed state across a transaction boundary should open their OWN
        connection to :attr:`path` instead of reusing this one.
        """
        if self._owned_conn is None:
            self._owned_conn = sqlite3.connect(self.path)
        return self._owned_conn

    def exists(self) -> bool:
        """Return whether the backing report DB file currently exists."""
        return self.path.is_file()

    def teardown(self) -> None:
        """Close the owned connection and remove the report DB file.

        Called after the run's evidence has been captured. Safe to call more
        than once: a missing file is ignored so teardown is idempotent.
        """
        if self._owned_conn is not None:
            self._owned_conn.close()
            self._owned_conn = None
        self.path.unlink(missing_ok=True)

    def __enter__(self) -> RunReportDB:
        """Enter the run scope (the file/schema were created in :meth:`create`)."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Tear down the report DB when the run scope exits."""
        self.teardown()


__all__ = [
    "RunReportDB",
    "report_db_path",
    "reports_root",
]
