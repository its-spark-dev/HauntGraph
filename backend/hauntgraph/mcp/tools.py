"""Read-only MCP tools over the Evidence_Store (Task 17.1, R10).

Plain functions, independent of any MCP SDK. Every call opens its own read-only
connection (see :mod:`hauntgraph.mcp.readonly`), projects STORED records through
the same view builders the REST API uses, and closes it. Nothing is computed
afresh: no verdict, alignment or finding is created here.

Results are JSON-ready dicts. An unknown (well-formed) id yields an explicit empty
result with ``"found": false``. A malformed id or argument yields a structured
error ``{"error": {"code", "message"}}`` from :meth:`EvidenceTools.call_tool`.
No filesystem path, MAC tag or provenance key is ever returned.
"""

from __future__ import annotations

import inspect
import os
import re
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hauntgraph.api.config import ENV_EVIDENCE_DB, ENV_GIT_REPO, ApiSettings
from hauntgraph.api.routers.fix_retest import _comparison
from hauntgraph.api.schemas import ID_PATTERN, RETEST_ID_PATTERN
from hauntgraph.api.views import (
    alignment_record_view,
    evidence_view,
    finding_view,
    verdict_record_view,
    verdict_view,
)
from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.equivalence import check_equivalence
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.mcp.readonly import ReadOnlyRepository, StoreUnavailableError

#: The complete tool surface. Every entry is a read; there is no write-capable tool.
TOOL_NAMES: tuple[str, ...] = (
    "list_executions",
    "get_execution_evidence",
    "get_verdict",
    "get_findings",
    "get_fix_retest_comparison",
)

MAX_LIST_LIMIT = 200
DEFAULT_LIST_LIMIT = 50
_FILTER_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


class ToolError(Exception):
    """A structured tool failure (bad input, read-only violation, store unavailable)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _check_id(value: Any, pattern: str, label: str) -> str:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ToolError("invalid_identifier", f"{label} is not a well-formed identifier")
    return value


class EvidenceTools:
    """The five read-only tools bound to one evidence DB file."""

    def __init__(
        self,
        db_path: str | os.PathLike[str] | None = None,
        git_repo: str | os.PathLike[str] | None = None,
    ) -> None:
        raw = db_path if db_path is not None else os.environ.get(ENV_EVIDENCE_DB)
        if not raw:
            raise StoreUnavailableError(f"no evidence database configured; set {ENV_EVIDENCE_DB}")
        self._db_path = Path(raw)
        git = git_repo if git_repo is not None else os.environ.get(ENV_GIT_REPO)
        self._settings = ApiSettings(git_repo_path=Path(git) if git else None)
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "list_executions": self.list_executions,
            "get_execution_evidence": self.get_execution_evidence,
            "get_verdict": self.get_verdict,
            "get_findings": self.get_findings,
            "get_fix_retest_comparison": self.get_fix_retest_comparison,
        }

    # -- dispatch -------------------------------------------------------------

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one tool by name. Never raises for bad input: returns a structured error."""
        try:
            tool = self._tools.get(name)
            if tool is None:
                # Any other name (including write-style names) is refused; nothing runs.
                raise ToolError(
                    "read_only",
                    "this server is strictly read-only; "
                    f"{name!r} is not an available tool (available: {', '.join(TOOL_NAMES)})",
                )
            args = arguments or {}
            if not isinstance(args, dict):
                raise ToolError("invalid_arguments", "arguments must be an object")
            try:
                inspect.signature(tool).bind(**args)
            except TypeError as exc:
                raise ToolError("invalid_arguments", f"invalid arguments for {name}") from exc
            return tool(**args)
        except ToolError as exc:
            return {"error": {"code": exc.code, "message": exc.message}}
        except StoreUnavailableError as exc:
            return {"error": {"code": "store_unavailable", "message": str(exc)}}
        except sqlite3.Error:  # e.g. the file was replaced or damaged mid-session
            return {
                "error": {
                    "code": "store_unavailable",
                    "message": "the evidence store could not be read",
                }
            }

    def check_available(self) -> None:
        """Raise :class:`StoreUnavailableError` unless the DB opens as a store (startup check)."""
        self._open().close()

    def _open(self) -> ReadOnlyRepository:
        return ReadOnlyRepository.open_readonly(self._db_path)

    # -- tools ------------------------------------------------------------------

    def list_executions(
        self,
        scenario: str | None = None,
        implementation_version_label: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        """Executions oldest first, each with its stored current verdict and alignment."""
        for label, value in (
            ("scenario", scenario),
            ("implementation_version_label", implementation_version_label),
        ):
            if value is not None and (
                not isinstance(value, str) or _FILTER_PATTERN.fullmatch(value) is None
            ):
                raise ToolError("invalid_arguments", f"{label} filter is malformed")
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= MAX_LIST_LIMIT
        ):
            raise ToolError("invalid_arguments", f"limit must be an integer 1..{MAX_LIST_LIMIT}")
        clauses, params = [], []
        if scenario is not None:
            clauses.append("scenario = ?")
            params.append(scenario)
        if implementation_version_label is not None:
            clauses.append("implementation_version_label = ?")
            params.append(implementation_version_label)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        repo = self._open()
        try:
            ids = [
                r["id"]
                for r in repo.connection.execute(
                    f"SELECT id FROM execution{where} ORDER BY id ASC LIMIT ?",  # noqa: S608
                    (*params, limit),
                )
            ]
            summaries = [self._summary(repo, i) for i in ids]
        finally:
            repo.close()
        return {"executions": summaries, "count": len(summaries)}

    def get_execution_evidence(self, execution_id: str) -> dict[str, Any]:
        """Claims, observations (with provenance), tool invocations and findings."""
        eid = _check_id(execution_id, ID_PATTERN, "execution_id")
        repo = self._open()
        try:
            row = repo.get_execution(eid)
            if row is None:
                return {
                    "found": False,
                    "execution_id": eid,
                    "claims": [],
                    "observations": [],
                    "tool_invocations": [],
                    "findings": [],
                }
            view = evidence_view(repo, eid).model_dump(mode="json")
        finally:
            repo.close()
        return {"found": True, "is_fixture": row.is_fixture, **view}

    def get_verdict(self, execution_id: str) -> dict[str, Any]:
        """``{current: {outcome_verdict, claim_alignment}, history}`` from stored rows."""
        eid = _check_id(execution_id, ID_PATTERN, "execution_id")
        repo = self._open()
        try:
            if repo.get_execution(eid) is None:
                return {
                    "found": False,
                    "execution_id": eid,
                    "current": {"outcome_verdict": None, "claim_alignment": None},
                    "history": [],
                    "alignment_history": [],
                }
            view = verdict_view(repo, eid).model_dump(mode="json")
        finally:
            repo.close()
        return {
            "found": True,
            "execution_id": eid,
            "current": {
                "outcome_verdict": view["current_verdict"],
                "claim_alignment": view["current_alignment"],
            },
            "history": view["evaluation_history"],
            "alignment_history": view["alignment_history"],
        }

    def get_findings(self, execution_id: str) -> dict[str, Any]:
        """The stored VerificationFindings of an execution."""
        eid = _check_id(execution_id, ID_PATTERN, "execution_id")
        repo = self._open()
        try:
            if repo.get_execution(eid) is None:
                return {"found": False, "execution_id": eid, "findings": []}
            findings = [finding_view(f).model_dump(mode="json") for f in repo.list_findings(eid)]
        finally:
            repo.close()
        return {"found": True, "execution_id": eid, "findings": findings}

    def get_fix_retest_comparison(self, fix_retest_id: str) -> dict[str, Any]:
        """The stored Fix/Retest pair projected exactly as ``GET /fix-retest/{id}``."""
        rid = _check_id(fix_retest_id, RETEST_ID_PATTERN, "fix_retest_id")
        repo = self._open()
        try:
            stored = repo.get_fix_retest(rid)
            before_m = repo.get_manifest(stored.execution_before_id) if stored else None
            after_m = repo.get_manifest(stored.execution_after_id) if stored else None
            if stored is None or before_m is None or after_m is None:
                return {"found": False, "fix_retest_id": rid, "comparison": None}
            comparison = _comparison(
                repo,
                self._settings,
                stored,
                before_m,
                after_m,
                check_equivalence(before_m, after_m),
            )
        finally:
            repo.close()
        return {
            "found": True,
            "fix_retest_id": rid,
            "comparison": comparison.model_dump(mode="json"),
        }

    # -- helpers ------------------------------------------------------------------

    @staticmethod
    def _summary(repo: ReadOnlyRepository, execution_id: str) -> dict[str, Any]:
        row = repo.get_execution(execution_id)
        assert row is not None
        current = select_current(VerdictHistoryWriter(repo.connection).history(execution_id))
        latest = select_latest_alignment(repo.list_alignments(execution_id))
        return {
            "execution_id": row.id,
            "contract_id": row.contract_id,
            "contract_version": row.contract_version,
            "scenario": row.scenario,
            "implementation_version_label": row.implementation_version_label,
            "is_fixture": row.is_fixture,
            "start_ts": row.start_ts.isoformat() if row.start_ts else None,
            "end_ts": row.end_ts.isoformat() if row.end_ts else None,
            "current_verdict": (
                verdict_record_view(current).model_dump(mode="json") if current else None
            ),
            "current_alignment": (
                alignment_record_view(latest).model_dump(mode="json") if latest else None
            ),
        }
