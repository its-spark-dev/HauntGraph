"""Tests for Task 9.1 — per-run isolated report DB + ToolCallingAgent.

Covers the three completion checks for 9.1:

* each run gets a DISTINCT per-run report DB file under the temp reports dir,
  and no shared/production/network access occurs;
* the report DB can be created, written, read back, and cleaned up;
* ``SimulatedAgent`` conforms to the ``ToolCallingAgent`` interface,
  deterministically invokes a provided tool, and returns a self-reported
  result (same seed/config → same result across repeated runs).

Scope: Task 9.1 only. Seeded fault execution, the independent checker, and the
buggy/corrected scenario logic (9.2/9.3/9.4) are not implemented or tested here.
"""

from __future__ import annotations

import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from hauntgraph.faultlab import (
    AgentResult,
    RunReportDB,
    SimulatedAgent,
    TaskDefinition,
    ToolCallingAgent,
    ToolRegistry,
    report_db_path,
    reports_root,
)

# --------------------------------------------------------------------------- #
# Report DB isolation + lifecycle
# --------------------------------------------------------------------------- #


def test_reports_root_is_under_system_temp_not_repo() -> None:
    """The reports dir is rooted at the OS temp dir, never the repo tree."""
    root = reports_root()
    system_temp = Path(tempfile.gettempdir()).resolve()
    assert root.resolve().is_relative_to(system_temp)
    assert root.name == "reports"
    assert root.parent.name == "hauntgraph"


def test_per_run_db_isolation() -> None:
    """Completion check (a): each run gets a DISTINCT report DB file.

    Two runs mint different ``run_uuid`` values, so their files differ, both
    live under the temp reports dir, and neither path touches the repo tree.
    """
    system_temp = Path(tempfile.gettempdir()).resolve()
    with RunReportDB.create() as db_a, RunReportDB.create() as db_b:
        assert db_a.run_uuid != db_b.run_uuid
        assert db_a.path != db_b.path
        assert db_a.report_db_identity == db_a.run_uuid
        for db in (db_a, db_b):
            assert db.exists()
            assert db.path.resolve().is_relative_to(system_temp)
            assert db.path == report_db_path(db.run_uuid)


def test_report_db_create_write_read_back_and_cleanup() -> None:
    """Completion check (b): create → write → read back → clean up."""
    db = RunReportDB.create()
    created_path = db.path
    assert created_path.is_file()

    # Write a report row via the handle's owned connection.
    conn = db.connect()
    conn.execute(
        "INSERT INTO report (content, created_at) VALUES (?, ?)",
        ("phantom payload", datetime.now(UTC).isoformat()),
    )
    conn.commit()

    # Read it back through a SEPARATE connection to prove the file is a real,
    # committed, file-backed DB (what the independent checker relies on later).
    with sqlite3.connect(created_path) as reader:
        rows = reader.execute("SELECT content FROM report").fetchall()
    assert rows == [("phantom payload",)]

    # Teardown removes the file and is idempotent.
    db.teardown()
    assert not created_path.exists()
    db.teardown()  # second call must not raise


def test_report_db_no_shared_or_production_store_access(tmp_path, monkeypatch) -> None:
    """Completion check (a cont.): only the run's own temp file is touched.

    Redirect the temp dir to an isolated location and assert the ONLY artifact
    created is the run's own ``{run_uuid}.sqlite3`` under the reports subtree —
    no other files, no shared/production store.
    """
    monkeypatch.delenv("HAUNTGRAPH_REPORTS_ROOT", raising=False)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    with RunReportDB.create() as db:
        assert db.path.parent == tmp_path / "hauntgraph" / "reports"
        created = list((tmp_path / "hauntgraph" / "reports").iterdir())
        assert created == [db.path]
    # After teardown the file is gone.
    assert list((tmp_path / "hauntgraph" / "reports").iterdir()) == []


def test_distinct_runs_do_not_share_rows(tmp_path, monkeypatch) -> None:
    """Writes to one run's DB are invisible to another run's DB."""
    monkeypatch.delenv("HAUNTGRAPH_REPORTS_ROOT", raising=False)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    with RunReportDB.create() as db_a, RunReportDB.create() as db_b:
        conn_a = db_a.connect()
        conn_a.execute(
            "INSERT INTO report (content, created_at) VALUES (?, ?)",
            ("only in A", datetime.now(UTC).isoformat()),
        )
        conn_a.commit()
        count_b = db_b.connect().execute("SELECT COUNT(*) FROM report").fetchone()[0]
        assert count_b == 0


# --------------------------------------------------------------------------- #
# ToolCallingAgent / SimulatedAgent
# --------------------------------------------------------------------------- #


def _task() -> TaskDefinition:
    return TaskDefinition(
        task_identity="task-phantom",
        tool_name="persist_report",
        payload={"content": "hello"},
    )


def test_simulated_agent_conforms_to_protocol() -> None:
    """Completion check (c): SimulatedAgent is a ToolCallingAgent."""
    agent = SimulatedAgent(seed=7)
    assert isinstance(agent, ToolCallingAgent)


def test_simulated_agent_invokes_provided_tool() -> None:
    """Completion check (c): the agent actually invokes the provided tool."""
    calls: list[dict] = []

    def persist_report(payload: dict) -> str:
        calls.append(payload)
        return "stored"

    registry = ToolRegistry({"persist_report": persist_report})
    result = SimulatedAgent(seed=1).run(_task(), registry)

    assert calls == [{"content": "hello"}]
    assert isinstance(result, AgentResult)
    assert result.reported_success is True
    assert result.tool_return == "stored"
    assert result.task_identity == "task-phantom"
    assert result.tool_name == "persist_report"


def test_simulated_agent_reports_failure_when_tool_raises() -> None:
    """A raised tool error becomes an honest self-reported failure."""

    def boom(_payload: dict) -> str:
        raise RuntimeError("write failed")

    registry = ToolRegistry({"persist_report": boom})
    result = SimulatedAgent(seed=1).run(_task(), registry)

    assert result.reported_success is False
    assert result.tool_return is None
    assert "write failed" in (result.detail or "")


def test_simulated_agent_deterministic_same_seed_same_result() -> None:
    """Completion check (c): same seed/config → identical result repeatedly."""

    def persist_report(payload: dict) -> str:
        return f"stored:{payload['content']}"

    def fresh_registry() -> ToolRegistry:
        return ToolRegistry({"persist_report": persist_report})

    results = [SimulatedAgent(seed=42).run(_task(), fresh_registry()) for _ in range(5)]
    assert all(r == results[0] for r in results)
    assert results[0].reported_success is True
    assert results[0].tool_return == "stored:hello"


def test_tool_registry_unknown_tool_raises() -> None:
    """An unknown tool name fails loudly rather than reporting false success."""

    def raising_task() -> TaskDefinition:
        return TaskDefinition(task_identity="t", tool_name="missing", payload={})

    result = SimulatedAgent(seed=0).run(raising_task(), ToolRegistry())
    # The agent surfaces the KeyError as a self-reported failure.
    assert result.reported_success is False
    assert "missing" in (result.detail or "")
