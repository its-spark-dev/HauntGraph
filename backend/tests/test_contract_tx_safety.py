"""Preflight Correction #3 — contract persistence transaction safety.

``persist_contract`` must insert the parent contract AND all conditions
atomically under BOTH the default sqlite3 transaction mode AND an
``isolation_level=None`` (autocommit) connection. A failure AFTER the parent
contract insert must leave NO partial contract row and NO conditions.
"""

from __future__ import annotations

import sqlite3

import pytest
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.models import ContractCondition, OutcomeContract, Predicate
from hauntgraph.store.schema import connect_memory, create_schema


class _FailingConnProxy:
    """Forwarding proxy over a sqlite3 connection that fails a chosen INSERT.

    ``conn.execute`` is read-only on a real sqlite3 Connection, so this proxy
    lets a test inject a failure mid-transaction while every other call (BEGIN,
    commit, rollback, the other executes) goes to the real connection.
    """

    def __init__(self, conn: sqlite3.Connection, *, fail_on: str, fail_on_call: int) -> None:
        self._conn = conn
        self._fail_on = fail_on
        self._fail_on_call = fail_on_call
        self._calls = 0

    def execute(self, sql: str, *args, **kwargs):
        if sql.startswith(self._fail_on):
            self._calls += 1
            if self._calls == self._fail_on_call:
                raise sqlite3.OperationalError("boom on the targeted insert")
        return self._conn.execute(sql, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def _contract_with_two_conditions() -> OutcomeContract:
    return OutcomeContract(
        name="persist report",
        version="1",
        conditions=[
            ContractCondition(
                observable_source="reports.db:row_a",
                predicate=Predicate(operator="exists"),
            ),
            ContractCondition(
                observable_source="reports.db:row_b",
                predicate=Predicate(operator="exists"),
            ),
        ],
    )


def _row_counts(conn: sqlite3.Connection) -> tuple[int, int]:
    contracts = conn.execute("SELECT COUNT(*) FROM outcome_contract").fetchone()[0]
    conditions = conn.execute("SELECT COUNT(*) FROM contract_condition").fetchone()[0]
    return contracts, conditions


@pytest.mark.parametrize("isolation_level", ["", None], ids=["default-mode", "autocommit-None"])
def test_failure_after_parent_insert_leaves_no_partial_contract(isolation_level) -> None:
    """A condition-insert failure rolls back the parent contract too.

    Runs under both the default sqlite3 transaction mode and the autocommit
    (``isolation_level=None``) mode the repository uses. Before the fix, the
    autocommit case would leak the parent contract row (``with conn:`` does not
    begin a transaction in that mode).
    """
    conn = connect_memory()
    conn.isolation_level = isolation_level
    create_schema(conn)
    before = _row_counts(conn)
    assert before == (0, 0)

    contract = _contract_with_two_conditions()

    # Force the SECOND condition insert to fail, AFTER the parent contract row
    # and the first condition have already been inserted within the tx. The
    # sqlite3 Connection.execute attribute is read-only, so we drive the failure
    # through a thin proxy that forwards everything to the real connection but
    # raises on the second contract_condition insert.
    proxy = _FailingConnProxy(conn, fail_on="INSERT INTO contract_condition", fail_on_call=2)
    with pytest.raises(sqlite3.OperationalError, match="boom"):
        persist_contract(proxy, contract)

    # NOTHING persisted: neither the parent contract nor the first condition.
    assert _row_counts(conn) == (0, 0)
    conn.close()


@pytest.mark.parametrize("isolation_level", ["", None], ids=["default-mode", "autocommit-None"])
def test_success_commits_contract_and_conditions(isolation_level) -> None:
    """The happy path commits the contract and all conditions under both modes."""
    conn = connect_memory()
    conn.isolation_level = isolation_level
    create_schema(conn)

    contract = _contract_with_two_conditions()
    persist_contract(conn, contract)
    assert _row_counts(conn) == (1, 2)
    conn.close()
