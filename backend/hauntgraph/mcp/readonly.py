"""A repository that can only read (Task 17.1, R10.2-R10.4).

``EvidenceRepository.__init__`` creates tables, seeds the ingestion counter and
inserts the provenance key. None of that may happen from the MCP_Server, so this
subclass skips it and enforces read-only at the SQLite level:

* the file is opened with the URI ``mode=ro`` (the OS-level handle is read-only), and
* ``PRAGMA query_only = ON`` makes every write statement fail on the connection.

Either alone blocks mutation, so a bug in a tool still cannot change the store.
The provenance key is read only to compute each Observation's ``verified`` flag;
it is never returned.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from hauntgraph.engine.clock import RealTimeClock
from hauntgraph.store.repository import EvidenceRepository


class StoreUnavailableError(Exception):
    """The evidence DB is missing or is not an initialised Evidence_Store."""


def connect_readonly(path: str | Path) -> sqlite3.Connection:
    """Open ``path`` read-only (``mode=ro`` URI plus ``query_only``); never creates a file."""
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise StoreUnavailableError("the evidence store does not exist")
    try:
        conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as exc:  # pragma: no cover - defensive
        raise StoreUnavailableError("the evidence store cannot be opened read-only") from exc
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


class ReadOnlyRepository(EvidenceRepository):
    """``EvidenceRepository`` read methods over a read-only connection."""

    def __init__(self, conn: sqlite3.Connection) -> None:  # noqa: D107 (no super().__init__)
        self._conn = conn
        self._clock = RealTimeClock()
        try:
            tables = {
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
            if "execution" not in tables:
                raise StoreUnavailableError("the file is not an initialised evidence store")
            row = (
                conn.execute("SELECT key FROM provenance_key WHERE id = 1").fetchone()
                if "provenance_key" in tables
                else None
            )
        except sqlite3.DatabaseError as exc:
            raise StoreUnavailableError("the file is not a readable evidence store") from exc
        # without a key no tag can verify: ``verified`` is then False, never fabricated True
        self._provenance_key = bytes(row[0]) if row is not None else b""

    @classmethod
    def open_readonly(cls, path: str | Path) -> ReadOnlyRepository:
        conn = connect_readonly(path)
        try:
            return cls(conn)
        except Exception:
            conn.close()
            raise
