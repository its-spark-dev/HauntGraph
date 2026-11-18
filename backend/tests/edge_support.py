"""Shared helpers for the Task 11.2 concurrency / edge example tests (``test_edge_*.py``).

Everything here builds REAL state: file-backed SQLite databases under ``tmp_path``,
separate connections per thread, the real repository / checker / engine. Nothing
fabricates a verdict. The helpers only reduce boilerplate (world setup, thread
orchestration with a start barrier, row inventories, leak checks).

Conventions:

* Each worker thread opens its OWN :class:`EvidenceRepository` (sqlite3 connections
  are thread-bound), then waits on the shared start barrier so all workers begin
  their critical section together.
* Threads are joined with a bounded timeout; a hang is a test failure, never a
  silent pass.
* ``no_leaks`` (a fixture) asserts that a test leaves no new file in the system-temp
  ``hauntgraph/reports`` directory; ``test_edge_zz_hygiene`` asserts the aggregate.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from hauntgraph.engine.clock import ManualClock, VirtualClock
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.faultlab import reports_root
from hauntgraph.models.contract import ContractCondition, OutcomeContract
from hauntgraph.models.evidence import ExecutionClaim, Observation, ToolInvocation
from hauntgraph.store.repository import EvidenceRepository

from tests.hypothesis_strategies import make_condition

T0 = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
WINDOW_MS = 5000
CONTRACT_VERSION = "1"
THREAD_TIMEOUT_S = 60.0

#: Tables that carry a per-execution evidence/verdict record (byte-comparable dumps).
VERDICT_TABLES = ("outcome_verdict", "claim_alignment", "verification_finding")
EVIDENCE_TABLES = ("observation", "execution_claim", "tool_invocation")


def ms(n: int) -> timedelta:
    return timedelta(milliseconds=n)


# -- world setup -------------------------------------------------------------


@dataclass(frozen=True)
class FileWorld:
    """A file-backed Evidence_Store holding one contract, one condition, one execution."""

    path: str
    contract: OutcomeContract
    execution_id: str
    is_fixture: bool

    @property
    def condition(self) -> ContractCondition:
        return self.contract.conditions[0]


def open_repo(path: str, clock: VirtualClock | None = None) -> EvidenceRepository:
    """A fresh repository (its own connection) on ``path`` with a manual clock at T0."""
    return EvidenceRepository.open(path, clock=clock or ManualClock(start=T0))


def make_file_world(
    tmp_path: Path,
    *,
    window_ms: int = WINDOW_MS,
    is_fixture: bool = True,
    filename: str = "evidence.sqlite3",
) -> FileWorld:
    """Create the DB file with a persisted contract and one execution starting at T0."""
    path = str(tmp_path / filename)
    clock = ManualClock(start=T0)
    repo = EvidenceRepository.open(path, clock=clock)
    try:
        contract = OutcomeContract(
            name="edge", version=CONTRACT_VERSION, conditions=[make_condition(window_ms)]
        )
        persist_contract(repo.connection, contract, clock=clock)
        xid = repo.insert_execution(
            contract.id, CONTRACT_VERSION, "edge", "impl", is_fixture, start_ts=T0
        )
    finally:
        repo.close()
    return FileWorld(path=path, contract=contract, execution_id=xid, is_fixture=is_fixture)


# -- record builders ---------------------------------------------------------


def claim(xid: str, status: str = "success", at: datetime = T0) -> ExecutionClaim:
    return ExecutionClaim(
        execution_id=xid,
        reported_status=status,  # type: ignore[arg-type]
        capture_ts=at,
        ingestion_seq=0,
        ingestion_ts=at,
    )


def tool(xid: str, attempt: int = 1, outcome: str = "committed", at: datetime = T0):
    return ToolInvocation(
        execution_id=xid,
        tool_name="persist_report",
        attempt_number=attempt,
        outcome=outcome,  # type: ignore[arg-type]
        capture_ts=at,
        ingestion_seq=0,
        ingestion_ts=at,
    )


def plain_observation(
    xid: str,
    condition_id: str | None,
    otype: str = "positive",
    at: datetime = T0,
    **overrides: Any,
) -> Observation:
    """A client-style observation (generic insert path, never trusted)."""
    return Observation(
        execution_id=xid,
        condition_id=condition_id,
        source="client",
        observation_type=otype,  # type: ignore[arg-type]
        capture_ts=at,
        ingestion_seq=0,
        ingestion_ts=at,
        classification="Recorded_Fact",
        **overrides,
    )


# -- thread orchestration ----------------------------------------------------

Worker = Callable[[int, threading.Barrier], Any]


def run_threads(
    workers: Sequence[Worker], *, timeout: float = THREAD_TIMEOUT_S
) -> tuple[list[Any], list[BaseException]]:
    """Run ``workers`` in threads sharing one start barrier; return (results, errors).

    Each worker is called as ``worker(index, start_barrier)`` and must call
    ``start_barrier.wait()`` once its resources (its own connection) are open. A
    thread still alive after ``timeout`` fails the test.
    """
    start = threading.Barrier(len(workers), timeout=timeout)
    results: list[Any] = [None] * len(workers)
    errors: list[BaseException] = []

    def wrap(i: int, fn: Worker) -> None:
        try:
            results[i] = fn(i, start)
        except BaseException as exc:  # noqa: BLE001 - report every failure to the test
            errors.append(exc)
            start.abort()

    threads = [
        threading.Thread(target=wrap, args=(i, fn), daemon=True) for i, fn in enumerate(workers)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
    hung = [t for t in threads if t.is_alive()]
    assert not hung, f"{len(hung)} worker thread(s) did not finish within {timeout}s"
    return results, errors


# -- inventories (read through an independent connection) --------------------


def allocated_seqs(path: str) -> list[int]:
    """Every COMMITTED seq allocation: evidence rows plus supersession boundaries."""
    conn = sqlite3.connect(path)
    try:
        rows = conn.execute(
            "SELECT ingestion_seq FROM observation "
            "UNION ALL SELECT ingestion_seq FROM tool_invocation "
            "UNION ALL SELECT ingestion_seq FROM execution_claim "
            "UNION ALL SELECT superseded_at_seq FROM observation "
            "WHERE superseded_at_seq IS NOT NULL"
        ).fetchall()
    finally:
        conn.close()
    return sorted(int(r[0]) for r in rows)


def committed_counter(path: str) -> int:
    conn = sqlite3.connect(path)
    try:
        (seq,) = conn.execute("SELECT seq FROM ingestion_counter WHERE id = 1").fetchone()
        return int(seq)
    finally:
        conn.close()


def count_rows(path: str, table: str) -> int:
    conn = sqlite3.connect(path)
    try:
        (n,) = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()  # noqa: S608
        return int(n)
    finally:
        conn.close()


def dump_tables(path: str, tables: Sequence[str]) -> dict[str, list[tuple]]:
    """Raw, byte-comparable rows of ``tables`` in insertion order."""
    conn = sqlite3.connect(path)
    try:
        return {
            t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid")]  # noqa: S608
            for t in tables
        }
    finally:
        conn.close()


def assert_prefix(before: list[tuple], after: list[tuple]) -> None:
    """``before`` is an unchanged leading slice of ``after`` (append-only history)."""
    assert after[: len(before)] == before, "existing history rows were rewritten"


def exec_sql(path: str, sql: str) -> None:
    """Run one raw statement on an independent connection (fault injection / relabel)."""
    conn = sqlite3.connect(path)
    try:
        conn.executescript(sql)
        conn.commit()
    finally:
        conn.close()


def fk_violations(path: str) -> list[tuple]:
    conn = sqlite3.connect(path)
    try:
        return [tuple(r) for r in conn.execute("PRAGMA foreign_key_check").fetchall()]
    finally:
        conn.close()


# -- leak checks -------------------------------------------------------------

#: Files that appeared in the report-DB directory during a test and were not removed.
LEAKED_REPORT_FILES: list[str] = []


def reports_listing() -> set[str]:
    root = reports_root()
    return {p.name for p in root.glob("*")} if root.exists() else set()


@pytest.fixture
def no_leaks() -> Iterator[None]:
    """Fail the test if it leaves a new file in the temp ``hauntgraph/reports`` dir."""
    before = reports_listing()
    yield
    new = sorted(reports_listing() - before)
    LEAKED_REPORT_FILES.extend(new)
    assert not new, f"test leaked report DB file(s): {new}"


def repo_tree_database_files() -> list[str]:
    """``.sqlite3`` / ``.db`` / ``.sqlite`` files anywhere in the repo tree (excluding tooling)."""
    root = Path(__file__).resolve().parents[2]
    # `.hauntgraph-local` holds the gitignored, operator-created MCP demo DB (make mcp-demo-db)
    skip = {".git", ".venv", "node_modules", ".hypothesis", ".pytest_cache", ".ruff_cache"}
    skip.add(".hauntgraph-local")
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        found.extend(
            str(Path(dirpath) / f) for f in filenames if f.endswith((".sqlite3", ".db", ".sqlite"))
        )
    return found
