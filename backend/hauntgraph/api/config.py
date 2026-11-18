"""Server-side API configuration (Task 12.1).

Everything that could touch the filesystem is decided HERE, from the environment
or from ``create_app(...)`` arguments. Nothing in a request can choose a path.

* ``HAUNTGRAPH_EVIDENCE_DB``: evidence DB file. Default: a unique file under
  ``<system temp>/hauntgraph/api/``, chosen at first use (nothing is created at
  import time).
* ``HAUNTGRAPH_GIT_REPO``: a server-readable Git repository used to verify fix
  claims. Default: none, so every fix claim stays ``unverified``.
* ``HAUNTGRAPH_LIMITS``: ``public_demo`` (default, limits ON) or ``unlimited`` (local
  development only). ``HAUNTGRAPH_TRUSTED_PROXIES``: comma-separated peer IPs whose
  ``X-Forwarded-For`` is honoured (default none: the header is ignored).
* TEST-ONLY ``HAUNTGRAPH_TEST_RUN_GATE_DIR``: a directory. When set, every scenario run
  blocks (after it holds its run slot) until a file appears in that directory, or
  ``RUN_GATE_TIMEOUT_SECONDS`` pass, then proceeds. It lets an end-to-end test hold run
  slots open deterministically. It is read only at app creation, adds no route, and is
  REFUSED at startup unless ``HAUNTGRAPH_LIMITS`` is set explicitly AND
  ``HAUNTGRAPH_TEST_HOOKS=1``. Never set it in a deployment.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from hauntgraph.api.capacity import RunSlots
from hauntgraph.api.limits import ENV_LIMITS as ENV_LIMITS_NAME
from hauntgraph.api.limits import ApiLimits
from hauntgraph.api.sweep import sweep_stale_report_dbs

ENV_EVIDENCE_DB = "HAUNTGRAPH_EVIDENCE_DB"
ENV_GIT_REPO = "HAUNTGRAPH_GIT_REPO"
ENV_TEST_RUN_GATE_DIR = "HAUNTGRAPH_TEST_RUN_GATE_DIR"
ENV_TEST_HOOKS = "HAUNTGRAPH_TEST_HOOKS"
#: Upper bound on how long a gated run waits before proceeding (test-only hook).
RUN_GATE_TIMEOUT_SECONDS = 30.0
RUN_GATE_POLL_SECONDS = 0.05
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
    limits: ApiLimits = field(default_factory=ApiLimits)
    slots: RunSlots = field(default_factory=lambda: RunSlots(None), repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _last_sweep: float = field(default=float("-inf"), repr=False)
    #: Serialises the get-or-create of the shared scenario contract in this process.
    contract_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    #: TEST-ONLY. None (the default) means runs are never gated.
    run_gate_dir: Path | None = None
    run_gate_timeout_seconds: float = RUN_GATE_TIMEOUT_SECONDS

    def hold_run_gate(self) -> bool:
        """Block until a file exists in the gate dir or the bounded wait ends.

        Returns True if released by a file, False on timeout (the run then proceeds).
        A no-op returning True when the gate is off.
        """
        gate = self.run_gate_dir
        if gate is None:
            return True
        deadline = time.monotonic() + self.run_gate_timeout_seconds
        while time.monotonic() < deadline:
            try:
                if any(gate.iterdir()):
                    return True
            except OSError:
                pass
            time.sleep(RUN_GATE_POLL_SECONDS)
        return False

    def resolve_db_path(self) -> Path:
        """Return the evidence DB path, choosing the default on first use."""
        with self._lock:
            if self.db_path is None:
                self.db_path = default_db_path()
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            return self.db_path

    def maybe_sweep(self) -> int:
        """Sweep stale report DBs at most once per interval (no-op when disabled)."""
        limits = self.limits
        if not limits.sweep_enabled:
            return 0
        with self._lock:
            now = time.monotonic()
            if now - self._last_sweep < limits.sweep_interval_seconds:
                return 0
            self._last_sweep = now
        return sweep_stale_report_dbs(limits.stale_report_seconds)


def settings_from_env(
    db_path: str | os.PathLike[str] | None = None,
    git_repo_path: str | os.PathLike[str] | None = None,
    limits: ApiLimits | None = None,
) -> ApiSettings:
    """Build settings from explicit arguments, falling back to the environment."""
    raw_db = db_path if db_path is not None else os.environ.get(ENV_EVIDENCE_DB)
    raw_git = git_repo_path if git_repo_path is not None else os.environ.get(ENV_GIT_REPO)
    resolved = limits if limits is not None else ApiLimits.from_env()
    gate = _run_gate_from_env()
    return ApiSettings(
        run_gate_dir=gate,
        db_path=Path(raw_db) if raw_db else None,
        git_repo_path=Path(raw_git) if raw_git else None,
        limits=resolved,
        slots=RunSlots(resolved.max_concurrent_runs),
    )


def _run_gate_from_env() -> Path | None:
    """Read the test-only run gate; refuse it unless both explicit test flags are set."""
    raw = os.environ.get(ENV_TEST_RUN_GATE_DIR)
    if not raw:
        return None
    if ENV_LIMITS_NAME not in os.environ or os.environ.get(ENV_TEST_HOOKS) != "1":
        raise ValueError(
            f"{ENV_TEST_RUN_GATE_DIR} is test-only and requires {ENV_LIMITS_NAME} to be set "
            f"and {ENV_TEST_HOOKS}=1"
        )
    gate = Path(raw)
    if not gate.is_dir():
        raise ValueError(f"{ENV_TEST_RUN_GATE_DIR} must name an existing directory")
    return gate
