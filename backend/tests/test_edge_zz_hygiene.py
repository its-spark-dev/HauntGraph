"""Task 11.2 final check: the ``test_edge_*`` files leave nothing behind.

Named ``zz`` so it runs after the other ``test_edge_*`` files in a normal collection. The
per-test ``no_leaks`` fixture (``edge_support``) records every file that appeared in the
system-temp ``hauntgraph/reports`` directory and was not removed; this test asserts that
ledger is empty, that the directory is currently free of leftovers from this run's tests,
and that no SQLite database file exists anywhere in the repository tree.
"""

from __future__ import annotations

from tests.edge_support import LEAKED_REPORT_FILES, repo_tree_database_files, reports_listing


def test_edge_tests_leave_no_report_dbs_and_no_sqlite_files_in_the_repo_tree() -> None:
    assert LEAKED_REPORT_FILES == []
    assert reports_listing() == set()
    assert repo_tree_database_files() == []


# --- session report-root isolation: leak checks stay strict, but only for OUR root ---------
def test_leak_check_detects_a_file_leaked_in_the_session_root() -> None:
    from hauntgraph.faultlab import reports_root

    root = reports_root()
    root.mkdir(parents=True, exist_ok=True)
    leaked = root / "99999999-9999-4999-8999-999999999999.sqlite3"
    before = reports_listing()
    leaked.write_text("x")
    try:
        assert reports_listing() - before == {leaked.name}  # what ``no_leaks`` would flag
    finally:
        leaked.unlink()


def test_leak_check_ignores_a_file_in_a_foreign_root(tmp_path) -> None:
    from hauntgraph.faultlab import reports_root

    foreign = tmp_path / "hauntgraph" / "reports"
    foreign.mkdir(parents=True)
    before = reports_listing()
    (foreign / "88888888-8888-4888-8888-888888888888.sqlite3").write_text("x")
    assert reports_listing() == before
    assert not reports_root().is_relative_to(tmp_path)


def test_session_root_is_private_not_the_shared_default() -> None:
    import tempfile
    from pathlib import Path

    from hauntgraph.faultlab import reports_root

    shared = Path(tempfile.gettempdir()) / "hauntgraph" / "reports"
    assert reports_root() != shared
