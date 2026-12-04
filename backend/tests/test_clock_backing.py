"""``execution.clock_backing``: recorded server-side from the real clock instance.

Display metadata only. It is never client input, never part of the manifest/digests/MAC,
and never read by verdict logic. API/view code must not use wall-clock ``audit_ts`` for
anything except echoing the stored Observation field.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import hauntgraph
import pytest
from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    RealTimeClock,
    clock_backing_of,
)
from hauntgraph.orchestration.phantom_success_slice import run_phantom_success_slice
from hauntgraph.store.schema import create_schema

from tests.api_support import SCENARIO_URL, make_client, open_repo, run


def test_clock_backing_of_maps_instances() -> None:
    assert clock_backing_of(ManualClock(start=datetime(2025, 1, 1, tzinfo=UTC))) == "manual"
    assert clock_backing_of(AcceleratedClock()) == "accelerated"
    assert clock_backing_of(RealTimeClock()) == "real_time"
    assert clock_backing_of(object()) is None


def test_api_run_records_manual_backing(tmp_path) -> None:
    client = make_client(tmp_path / "e.sqlite3")
    xid = run(client, "buggy")["execution_id"]
    assert client.get(f"/executions/{xid}").json()["clock_backing"] == "manual"


def test_slice_accelerated_mode_records_accelerated_backing(tmp_path) -> None:
    result = run_phantom_success_slice(tmp_path / "acc.sqlite3", "accelerated")
    repo = open_repo(tmp_path / "acc.sqlite3")
    try:
        for run_summary in (result.before, result.after):
            row = repo.get_execution(run_summary.execution_id)
            assert row is not None and row.clock_backing == "accelerated"
    finally:
        repo.close()


def test_slice_manual_mode_records_manual_backing(tmp_path) -> None:
    result = run_phantom_success_slice(tmp_path / "man.sqlite3", "manual")
    repo = open_repo(tmp_path / "man.sqlite3")
    try:
        row = repo.get_execution(result.before.execution_id)
        assert row is not None and row.clock_backing == "manual"
    finally:
        repo.close()


@pytest.mark.parametrize("field", ["clock_backing", "clock", "clock_basis"])
def test_request_body_cannot_set_clock_backing(tmp_path, field) -> None:
    client = make_client(tmp_path / "e.sqlite3")
    resp = client.post(SCENARIO_URL, json={"impl": "buggy", field: "accelerated"})
    assert resp.status_code == 400, resp.text


def test_check_constraint_rejects_unknown_backing(tmp_path) -> None:
    conn = sqlite3.connect(tmp_path / "c.sqlite3")
    create_schema(conn)
    conn.execute("PRAGMA foreign_keys = OFF")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO execution (id, contract_id, contract_version, clock_backing) "
            "VALUES ('exe_x', 'ctr_x', '1', 'sundial')"
        )
    conn.close()


def test_old_store_migrates_and_reports_unknown(tmp_path) -> None:
    db = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    create_schema(conn)
    # Rebuild `execution` as an older store had it: no clock_backing column.
    # Portable across SQLite versions: no ALTER TABLE ... DROP COLUMN (it fails on columns that
    # carry a CHECK constraint on some builds). `execution` has no indexes or triggers.
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    conn.execute("""
        CREATE TABLE execution_legacy (
            id TEXT PRIMARY KEY,
            contract_id TEXT NOT NULL REFERENCES outcome_contract(id),
            contract_version TEXT NOT NULL,
            scenario TEXT,
            implementation_version_label TEXT,
            change_reference TEXT,
            start_ts TEXT,
            end_ts TEXT,
            is_fixture INTEGER NOT NULL DEFAULT 1
        )
        """)
    conn.execute(
        "INSERT INTO execution_legacy (id, contract_id, contract_version, scenario, "
        "implementation_version_label, change_reference, start_ts, end_ts, is_fixture) "
        "SELECT id, contract_id, contract_version, scenario, implementation_version_label, "
        "change_reference, start_ts, end_ts, is_fixture FROM execution"
    )
    conn.execute("DROP TABLE execution")
    conn.execute("ALTER TABLE execution_legacy RENAME TO execution")
    conn.execute("PRAGMA legacy_alter_table = OFF")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) "
        "VALUES ('ctr_old', 'old', '1', '2025-01-01T00:00:00+00:00')"
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, is_fixture) "
        "VALUES ('exe_" + "0" * 26 + "', 'ctr_old', '1', 'phantom_success', 1)"
    )
    conn.commit()
    assert "clock_backing" not in {r[1] for r in conn.execute("PRAGMA table_info(execution)")}
    conn.close()

    client = make_client(db)
    body = client.get(f"/executions/exe_{'0' * 26}").json()
    assert body["clock_backing"] == "unknown"
    check = sqlite3.connect(db)
    assert "clock_backing" in {r[1] for r in check.execute("PRAGMA table_info(execution)")}
    check.close()
    # new runs on the migrated store record their backing
    xid = run(client, "buggy")["execution_id"]
    assert client.get(f"/executions/{xid}").json()["clock_backing"] == "manual"


def test_backing_does_not_change_verdicts(tmp_path) -> None:
    manual = run_phantom_success_slice(tmp_path / "m.sqlite3", "manual")
    accel = run_phantom_success_slice(tmp_path / "a.sqlite3", "accelerated")
    for role in ("before", "after"):
        m, a = getattr(manual, role), getattr(accel, role)
        assert m.current_verdict.verdict == a.current_verdict.verdict
        assert m.alignment.alignment == a.alignment.alignment
        assert m.manifest.logical_input_digest == a.manifest.logical_input_digest


def test_api_code_only_echoes_audit_ts() -> None:
    """Mirror of the engine clock-domain rule: API/view code never reads ``audit_ts``.

    The only permitted code use is the field-for-field echo of the stored Observation
    (``audit_ts=o.audit_ts``) and the response-schema field declaration.
    """
    api_dir = Path(hauntgraph.__file__).parent / "api"
    offenders: list[str] = []
    for path in sorted(api_dir.rglob("*.py")):
        for no, line in enumerate(path.read_text().splitlines(), start=1):
            code = line.split("#", 1)[0]
            if "audit_ts" not in code:
                continue
            if re.fullmatch(r"\s*audit_ts=o\.audit_ts,\s*", code):
                continue  # echo of the stored field
            if re.fullmatch(r"\s*audit_ts: datetime \| None\s*", code):
                continue  # response schema declaration
            offenders.append(f"{path.name}:{no}: {line.strip()}")
    assert not offenders, offenders
