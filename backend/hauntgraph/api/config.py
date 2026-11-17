"""Server-side API configuration (Task 12.1).

Everything that could touch the filesystem is decided HERE, from the environment
or from ``create_app(...)`` arguments. Nothing in a request can choose a path.

* ``HAUNTGRAPH_EVIDENCE_DB``: evidence DB file. Default: a unique file under
  ``<system temp>/hauntgraph/api/``, chosen at first use (nothing is created at
  import time).
* ``HAUNTGRAPH_GIT_REPO``: a server-readable Git repository used to verify fix
  claims. Default: none, so every fix claim stays ``unverified``.
"""

from __future__ import annotations

import os
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

ENV_EVIDENCE_DB = "HAUNTGRAPH_EVIDENCE_DB"
ENV_GIT_REPO = "HAUNTGRAPH_GIT_REPO"
#: The only browser origin allowed to call the API (the Vite dev server).
DEV_FRONTEND_ORIGIN = "http://localhost:5173"


def default_db_path() -> Path:
    """A fresh, unique evidence DB path under the system temp dir (not created)."""
    return (
        Path(tempfile.gettempdir()) / "hauntgraph" / "api" / f"evidence_{uuid.uuid4().hex}.sqlite3"
    )


@dataclass
class ApiSettings:
    """Per-application settings. ``db_path`` is resolved lazily and then fixed."""

    db_path: Path | None = None
    git_repo_path: Path | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    #: Serialises the get-or-create of the shared scenario contract in this process.
    contract_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def resolve_db_path(self) -> Path:
        """Return the evidence DB path, choosing the default on first use."""
        with self._lock:
            if self.db_path is None:
                self.db_path = default_db_path()
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            return self.db_path


def settings_from_env(
    db_path: str | os.PathLike[str] | None = None,
    git_repo_path: str | os.PathLike[str] | None = None,
) -> ApiSettings:
    """Build settings from explicit arguments, falling back to the environment."""
    raw_db = db_path if db_path is not None else os.environ.get(ENV_EVIDENCE_DB)
    raw_git = git_repo_path if git_repo_path is not None else os.environ.get(ENV_GIT_REPO)
    return ApiSettings(
        db_path=Path(raw_db) if raw_db else None,
        git_repo_path=Path(raw_git) if raw_git else None,
    )
