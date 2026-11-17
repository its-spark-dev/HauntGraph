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
