"""Fixture-classification preflight: ``is_fixture`` is derived from the execution row.

Covers R6.9/R11.7: laboratory evidence must not be relabelable as real. Limit: an
in-process boundary; raw DB write access can still edit rows and re-forge tags.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.identity import INDEPENDENT_CHECKER_SOURCE, condition_binding_digest
from hauntgraph.faultlab import IndependentChecker, RunReportDB, scenario_evidence_is_fixture
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store import repository as repo_mod
from hauntgraph.store.repository import (
    EvidenceRepository,
    FixtureClassificationError,
)

T0 = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
COND = ContractCondition(
    id="cnd_fx", observable_source="report_db.rows", predicate=Predicate(operator="exists")
)


@pytest.fixture
def repo():
    r = EvidenceRepository.open_memory(clock=ManualClock(start=T0))
    yield r
    r.close()


def _seed(repo: EvidenceRepository, is_fixture: bool) -> str:
    conn = repo.connection
    contract_id, exe = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, f"c-{contract_id}", "1", T0.isoformat()),
    )
    conn.execute(
        "INSERT OR IGNORE INTO contract_condition (id, contract_id, observable_source, "
        "predicate_json, observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (COND.id, contract_id, "report_db.rows", '{"operator": "exists"}', 5000, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (exe, contract_id, "1", "s", "buggy", int(is_fixture)),
    )
    conn.commit()
    return exe


def _obs(exe: str, **kw) -> Observation:
    return Observation(
        execution_id=exe,
        condition_id=None,
        source=INDEPENDENT_CHECKER_SOURCE,
        observation_type="positive",
        capture_ts=T0,
        ingestion_seq=0,
        ingestion_ts=T0,
        classification="Recorded_Fact",
        **kw,
    )


def _insert(repo, path: str, obs: Observation) -> Observation:
    if path == "generic":
        return repo.insert_observation(obs)
    return repo.trusted_observation_writer().insert_checker_observation(
        obs,
        source_of_truth_id="run-1",
        snapshot_id="snap",
        condition_binding=condition_binding_digest(COND, "1"),
    )


PATHS = ["generic", "trusted"]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("fixture", [True, False])
def test_none_derives_from_execution_and_round_trips(repo, path, fixture) -> None:
    exe = _seed(repo, fixture)
    stored = _insert(repo, path, _obs(exe))
    assert stored.is_fixture is fixture
    assert repo.get_observation(stored.id).is_fixture is fixture


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("fixture", [True, False])
def test_explicit_matching_value_accepted(repo, path, fixture) -> None:
    exe = _seed(repo, fixture)
    assert _insert(repo, path, _obs(exe, is_fixture=fixture)).is_fixture is fixture


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("fixture", [True, False])
def test_explicit_mismatch_rejected_and_store_unchanged(repo, path, fixture) -> None:
    exe = _seed(repo, fixture)
    before = repo.committed_seq_cutoff()
    bad = _obs(exe, is_fixture=not fixture)
    with pytest.raises(FixtureClassificationError):
        _insert(repo, path, bad)
    assert repo.committed_seq_cutoff() == before
    assert repo.get_observation(bad.id) is None
    (n,) = repo.connection.execute("SELECT COUNT(*) FROM observation").fetchone()
    assert n == 0
    # The store still accepts a correct insert and continues the sequence.
    assert _insert(repo, path, _obs(exe)).ingestion_seq == before + 1


def test_imported_observation_path_is_validated(repo) -> None:
    exe = _seed(repo, True)
    with pytest.raises(FixtureClassificationError):
        repo.ingest_imported_observation(_obs(exe, is_fixture=False))
    assert repo.ingest_imported_observation(_obs(exe)).is_fixture is True


def test_unknown_execution_keeps_fk_error(repo) -> None:
    import sqlite3

    before = repo.committed_seq_cutoff()
    with pytest.raises(sqlite3.IntegrityError):
        repo.insert_observation(_obs("exc_missing"))
    assert repo.committed_seq_cutoff() == before


# -- MAC coverage ----------------------------------------------------------


def test_flip_in_memory_and_in_db_invalidates_mac(repo) -> None:
    exe = _seed(repo, True)
    good = _insert(repo, "trusted", _obs(exe))
    v = repo.provenance_verifier()
    assert v.verify(good) and v.verify(repo.get_observation(good.id))
    assert not v.verify(good.model_copy(update={"is_fixture": False}))
    repo.connection.execute("UPDATE observation SET is_fixture = 0 WHERE id = ?", (good.id,))
    assert not v.verify(repo.get_observation(good.id))


def test_verifier_fails_closed_for_none_or_non_bool(repo) -> None:
    exe = _seed(repo, True)
    good = _insert(repo, "trusted", _obs(exe))
    v = repo.provenance_verifier()
    assert v.verify(good)
    assert not v.verify(good.model_copy(update={"is_fixture": None}))
    assert not v.verify(good.model_copy(update={"is_fixture": 1}))


def test_mac_label_is_v4_and_v3_tag_no_longer_verifies(repo) -> None:
    assert repo_mod._MAC_VERSION == "hg-provenance-v4"
    exe = _seed(repo, True)
    good = _insert(repo, "trusted", _obs(exe))
    import hashlib
    import hmac
    import json

    canonical = json.dumps(
        [
            "hg-provenance-v3",
            good.id,
            good.execution_id,
            good.condition_id,
            good.producer_id,
            good.source_of_truth_id,
            good.snapshot_id,
            good.condition_binding,
            good.observation_type,
            good.capture_ts.isoformat(),
            good.timestamp_trusted,
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    v3 = hmac.new(repo._provenance_key, canonical.encode("ascii"), hashlib.sha256).hexdigest()
    assert v3 != good.provenance_mac
    assert not repo.provenance_verifier().verify(good.model_copy(update={"provenance_mac": v3}))


# -- checker ---------------------------------------------------------------


@pytest.mark.parametrize("fixture", [True, False])
def test_checker_default_derives_from_execution(fixture) -> None:
    clock = ManualClock(start=T0)
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        try:
            exe = _seed(repo, fixture)
            checker = IndependentChecker(
                db=db, repo=repo, clock=clock, condition=COND, contract_version="1"
            )
            obs = checker.check(execution_id=exe, window_start=T0, window_ms=5000)
            assert obs.is_fixture is fixture
            assert repo.provenance_verifier().verify(repo.get_observation(obs.id))
            assert scenario_evidence_is_fixture(repo, exe) is fixture
            bad = IndependentChecker(
                db=db,
                repo=repo,
                clock=clock,
                condition=COND,
                contract_version="1",
                is_fixture=not fixture,
            )
            with pytest.raises(FixtureClassificationError):
                bad.check(execution_id=exe, window_start=T0, window_ms=5000)
        finally:
            repo.close()


# -- no relabel path -------------------------------------------------------


def test_supersession_preserves_is_fixture(repo) -> None:
    for fixture in (True, False):
        exe = _seed(repo, fixture)
        obs = _insert(repo, "trusted", _obs(exe))
        repo.supersede_observation(obs.id)
        after = repo.get_observation(obs.id)
        assert after.is_fixture is fixture and after.status == "superseded"
        assert repo.provenance_verifier().verify(after)


def test_repository_has_no_relabel_statement_or_method() -> None:
    src = Path(repo_mod.__file__).read_text()
    for stmt in re.findall(r"UPDATE\s+\w+\s+SET[^\"]*", src, flags=re.IGNORECASE):
        assert "is_fixture" not in stmt, stmt
    public = [n for n in dir(EvidenceRepository) if not n.startswith("_")]
    assert not [n for n in public if "fixture" in n.lower() or n.startswith(("update", "set_"))]
    # Task 10.1 added the one creation path; Task 13.4 added the single guarded completion
    # write. There is no other way to create or change an execution row (no update/relabel
    # API, asserted above), and the completion UPDATE can only fill a NULL end_ts.
    assert [n for n in public if n.endswith("_execution") and "get" not in n] == [
        "complete_execution",
        "insert_execution",
    ]
    execution_updates = re.findall(r"UPDATE\s+execution\s+SET[^\"]*", src, flags=re.IGNORECASE)
    assert execution_updates == ["UPDATE execution SET end_ts = ? WHERE id = ? AND end_ts IS NULL"]
