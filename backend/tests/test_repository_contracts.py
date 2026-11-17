"""Read-only contract helpers on EvidenceRepository (Task 12.1)."""

from __future__ import annotations

from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.store.repository import EvidenceRepository


def _contract(name: str, version: str = "1") -> OutcomeContract:
    cond = ContractCondition(
        observable_source="report_db.rows",
        predicate=Predicate(operator="exists"),
        observation_window_ms=1234,
        required=True,
    )
    return OutcomeContract(name=name, version=version, conditions=[cond])


def test_get_and_list_contracts_round_trip() -> None:
    repo = EvidenceRepository.open_memory()
    try:
        a = persist_contract(repo.connection, _contract("alpha"))
        b = persist_contract(repo.connection, _contract("alpha", "2"))
        c = persist_contract(repo.connection, _contract("beta"))
        assert repo.get_contract(a.id) == a
        assert repo.get_contract("ctr_missing") is None
        assert [x.id for x in repo.list_contracts("alpha")] == [a.id, b.id]
        assert [x.id for x in repo.list_contracts()] == [a.id, b.id, c.id]
        assert repo.list_contracts("nope") == []
    finally:
        repo.close()
