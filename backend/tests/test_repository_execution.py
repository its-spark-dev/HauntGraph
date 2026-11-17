"""Task 10.1 repository additions: execution creation, list helpers, finding dedupe."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.evidence import VerificationFinding
from hauntgraph.models.ids import new_execution_id
from hauntgraph.store.repository import EvidenceRepository

T0 = datetime(2025, 1, 1, 12, tzinfo=UTC)


@pytest.fixture
def repo():
    r = EvidenceRepository.open_memory()
    yield r
    r.close()


@pytest.fixture
def contract(repo):
    c = OutcomeContract(
        name="c",
        version="1",
        conditions=[
            ContractCondition(observable_source="s", predicate=Predicate(operator="exists"))
        ],
    )
    return persist_contract(repo.connection, c)


def test_insert_execution_roundtrip_and_fixture_flag(repo, contract):
    xid = repo.insert_execution(contract.id, "1", "scn", "impl-a", True, T0)
    assert xid.startswith("exe_")
    assert new_execution_id().startswith("exe_")
    row = repo.get_execution(xid)
    assert row is not None and row.is_fixture is True
    assert (row.contract_id, row.contract_version, row.start_ts) == (contract.id, "1", T0)
    other = repo.insert_execution(contract.id, "1", "scn", "impl-b", False, T0)
    assert other != xid and repo.get_execution(other).is_fixture is False
    assert not hasattr(repo, "update_execution")


def test_insert_execution_rejects_unknown_contract_or_version(repo, contract):
    with pytest.raises(ValueError):
        repo.insert_execution(contract.id, "2", "scn", "x", True, T0)
    with pytest.raises(ValueError):
        repo.insert_execution("ctr_missing", "1", "scn", "x", True, T0)
    with pytest.raises(TypeError):
        repo.insert_execution(contract.id, "1", "scn", "x", 1, T0)  # type: ignore[arg-type]


def test_insert_finding_once_keeps_original_id(repo, contract):
    xid = repo.insert_execution(contract.id, "1", "scn", "x", True, T0)
    cid = contract.conditions[0].id
    make = lambda: VerificationFinding(  # noqa: E731
        execution_id=xid,
        condition_id=cid,
        kind="evidence_gap",
        classification="Unknown",
        note="n",
    )
    first = repo.insert_finding_once(make())
    again = repo.insert_finding_once(make())
    assert again.id == first.id and len(repo.list_findings(xid)) == 1
    different = VerificationFinding(
        execution_id=xid, condition_id=cid, kind="evidence_gap", classification="Unknown", note="m"
    )
    assert repo.insert_finding_once(different).id != first.id
    assert len(repo.list_findings(xid)) == 2
    assert repo.find_equivalent_finding(different) is not None
