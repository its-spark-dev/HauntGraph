"""Task 10.1: the Phantom_Success vertical slice, end to end.

Real agents, real isolated report DBs, the real IndependentChecker, the real
engine and a real SQLite Evidence_Store file. Nothing is mocked and no verdict is
synthesised. Every id asserted here is re-fetched from the store.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter
from hauntgraph.faultlab import impl_buggy, impl_corrected, reports_root
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import ExecutionClaim
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import (
    LOGICAL_START,
    run_phantom_success_slice,
)
from hauntgraph.orchestration.results import SCHEMA_VERSION, SliceResult
from hauntgraph.store.repository import EvidenceRepository

from tests.trusted_fixtures import untrusted_observation

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent
MODULE = "hauntgraph.orchestration.phantom_success_slice"


def _reports() -> set[str]:
    root = reports_root()
    return {p.name for p in root.glob("*")} if root.exists() else set()


@pytest.fixture(scope="module")
def slice_run(tmp_path_factory):
    """One manual-clock run shared by the read-only tests."""
    before_reports = _reports()
    db = tmp_path_factory.mktemp("slice") / "evidence.sqlite3"
    result = run_phantom_success_slice(db, "manual")
    return db, result, before_reports


@pytest.fixture
def fresh_run(tmp_path):
    """A private run (and reopened repo on a later clock) for mutating tests."""
    db = tmp_path / "evidence.sqlite3"
    result = run_phantom_success_slice(db, "manual")
    clock = ManualClock(start=LOGICAL_START + timedelta(hours=1))
    repo = EvidenceRepository.open(str(db), clock=clock)
    yield result, repo, clock
    repo.close()


def _count(repo: EvidenceRepository, table: str, execution_id: str) -> int:
    (n,) = repo.connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE execution_id = ?",  # noqa: S608
        (execution_id,),
    ).fetchone()
    return n


def _rows(repo: EvidenceRepository, table: str, execution_id: str) -> list[tuple]:
    cur = repo.connection.execute(
        f"SELECT * FROM {table} WHERE execution_id = ? ORDER BY rowid",  # noqa: S608
        (execution_id,),
    )
    return [tuple(r) for r in cur.fetchall()]


def test_phantom_success_vertical_slice(slice_run):
    _db, result, _ = slice_run
    before, after = result.before, result.after

    # BUGGY: claims success, real rollback, nothing committed, independent VIOLATION.
    assert [c.reported_status for c in before.claims] == ["success"]
    assert [(t.attempt_number, t.outcome) for t in before.tool_invocations] == [(1, "rolled_back")]
    assert [o.observation_type for o in before.observations] == [
        "provisional_negative",
        "authoritative_negative",
    ]
    assert all(o.row_count == 0 for o in before.observations)
    assert before.current_verdict.verdict == "VIOLATION"
    assert before.alignment.alignment == "OVERCLAIM"

    # CORRECTED: rolled_back then committed, one committed row, VERIFIED/MATCH.
    assert [c.reported_status for c in after.claims] == ["success"]
    assert [(t.attempt_number, t.outcome) for t in after.tool_invocations] == [
        (1, "rolled_back"),
        (2, "committed"),
    ]
    assert [o.observation_type for o in after.observations] == ["positive"]
    assert after.observations[0].row_count == 1
    assert after.current_verdict.verdict == "VERIFIED"
    assert after.alignment.alignment == "MATCH"

    # Clean runs persist ONLY support findings, referencing the real observations.
    for run, decisive in ((before, "authoritative_negative"), (after, "positive")):
        assert [f.kind for f in run.findings] == ["support"]
        (finding,) = run.findings
        decisive_ids = [o.id for o in run.observations if o.observation_type == decisive]
        assert finding.observation_ids == decisive_ids and decisive_ids
        assert finding.condition_id == result.contract.condition_ids[0]

    assert result.ok, [c for c in result.checks if not c.passed]
    assert result.schema_version == SCHEMA_VERSION


def test_equivalence_identities_fixtures_and_fix_evidence(slice_run):
    _db, result, _ = slice_run
    cmp_ = result.comparison
    assert cmp_.equivalence.equivalent and all(cmp_.equivalence.field_matches.values())
    assert len(cmp_.equivalence.field_matches) == 6
    assert result.before.report_db_identity != result.after.report_db_identity
    assert result.before.manifest.contract_id == result.after.manifest.contract_id
    assert result.before.manifest.contract_version == result.after.manifest.contract_version
    assert result.before.manifest.implementation_version_label != (
        result.after.manifest.implementation_version_label
    )
    for run in (result.before, result.after):
        assert run.is_fixture and run.evidence_is_fixture
        assert all(o.is_fixture is True for o in run.observations)
        assert run.manifest.change_reference is None
    assert cmp_.fix_evidence.status == "unverified"
    assert cmp_.fix_evidence.fix_case == "existing_impls_compared"
    assert not cmp_.fix_evidence.git_confirmed
    assert "not a development-time fix" in cmp_.label
    assert (cmp_.before_verdict, cmp_.after_verdict) == ("VIOLATION", "VERIFIED")


def test_manifest_source_digests_are_sha256_of_implementation_files(slice_run):
    _db, result, _ = slice_run
    assert (
        result.before.manifest.source_digest
        == hashlib.sha256(Path(impl_buggy.__file__).read_bytes()).hexdigest()
    )
    assert (
        result.after.manifest.source_digest
        == hashlib.sha256(Path(impl_corrected.__file__).read_bytes()).hexdigest()
    )
    assert result.comparison.source_digests_differ


def test_every_id_in_result_exists_in_store(slice_run):
    db, result, _ = slice_run
    repo = EvidenceRepository.open(str(db))
    try:
        ids = result.all_ids()
        for eid in ids["execution"]:
            assert repo.get_execution(eid) is not None
        for mid in ids["run_manifest"]:
            (n,) = repo.connection.execute(
                "SELECT COUNT(*) FROM run_manifest WHERE id = ?", (mid,)
            ).fetchone()
            assert n == 1
        for cid in ids["execution_claim"]:
            assert repo.get_claim(cid) is not None
        for tid in ids["tool_invocation"]:
            assert repo.get_tool_invocation(tid) is not None
        for oid in ids["observation"]:
            assert repo.get_observation(oid) is not None
        for fid in ids["verification_finding"]:
            assert repo.get_finding(fid) is not None
        for table in ("outcome_verdict", "claim_alignment"):
            for rid in ids[table]:
                (n,) = repo.connection.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE id = ?", (rid,)  # noqa: S608
                ).fetchone()
                assert n == 1
        for run in (result.before, result.after):
            history = VerdictHistoryWriter(repo.connection).current(run.execution_id)
            assert history.current is not None
            assert history.current.id == run.current_verdict.id
            assert [v.id for v in history.history] == [v.id for v in run.verdict_history]
            assert history.current.seq_cutoff == run.current_verdict.seq_cutoff
        # The result is JSON-serialisable and round-trips.
        assert SliceResult.model_validate_json(result.model_dump_json()) == result
    finally:
        repo.close()


def test_idempotent_repersistence_and_append_only_history(fresh_run):
    result, repo, clock = fresh_run
    run = result.before
    xid = run.execution_id
    current = run.current_verdict
    kwargs = dict(evaluation_time=current.evaluation_time, seq_cutoff=current.seq_cutoff)
    counts = {
        t: _count(repo, t, xid)
        for t in ("outcome_verdict", "claim_alignment", "verification_finding")
    }
    first = evaluate_and_persist(repo, clock, xid, **kwargs)
    second = evaluate_and_persist(repo, clock, xid, **kwargs)
    assert not first.new_verdict_row and not second.new_verdict_row
    assert not first.new_alignment_row and not second.new_alignment_row
    assert first.new_finding_ids == [] and second.new_finding_ids == []
    assert first.verdict_record.id == current.id
    assert counts == {
        t: _count(repo, t, xid)
        for t in ("outcome_verdict", "claim_alignment", "verification_finding")
    }

    # A later evaluation (new time) appends exactly one verdict row; earlier rows untouched.
    earlier = _rows(repo, "outcome_verdict", xid)
    clock.advance(1000)
    later = evaluate_and_persist(repo, clock, xid)
    assert later.new_verdict_row and later.verdict == "VIOLATION"
    now_rows = _rows(repo, "outcome_verdict", xid)
    assert len(now_rows) == len(earlier) + 1 and now_rows[: len(earlier)] == earlier
    assert counts["claim_alignment"] == _count(repo, "claim_alignment", xid)
    assert counts["verification_finding"] == _count(repo, "verification_finding", xid)


def test_accelerated_clock_gives_same_outcomes(tmp_path):
    result = run_phantom_success_slice(tmp_path / "acc.sqlite3", "accelerated")
    assert result.clock_mode == "accelerated"
    assert result.ok, [c for c in result.checks if not c.passed]
    assert (result.before.current_verdict.verdict, result.before.alignment.alignment) == (
        "VIOLATION",
        "OVERCLAIM",
    )
    assert (result.after.current_verdict.verdict, result.after.alignment.alignment) == (
        "VERIFIED",
        "MATCH",
    )


def test_no_leftover_report_dbs_or_repo_artifacts(slice_run):
    _db, _result, before_reports = slice_run
    assert _reports() == before_reports
    skip = {".venv", ".git", "node_modules", ".hypothesis", ".hauntgraph-local"}  # demo DB
    stray = [
        p
        for ext in ("*.sqlite3", "*.sqlite", "*.db")
        for p in REPO_ROOT.rglob(ext)
        if not skip & set(p.relative_to(REPO_ROOT).parts)
    ]
    assert stray == []


def test_refuses_existing_db_without_overwrite(tmp_path):
    db = tmp_path / "e.sqlite3"
    db.write_bytes(b"keep me")
    with pytest.raises(FileExistsError):
        run_phantom_success_slice(db)
    assert db.read_bytes() == b"keep me"
    assert run_phantom_success_slice(db, overwrite=True).ok


def test_forged_untagged_positive_is_excluded_and_reported_once(fresh_run):
    result, repo, clock = fresh_run
    run = result.before
    xid = run.execution_id
    cond = ContractCondition(
        id=result.contract.condition_ids[0],
        observable_source="report_db.rows",
        predicate=Predicate(operator="exists"),
    )
    forged = untrusted_observation(
        repo, xid, cond, "positive", run.window_start + timedelta(milliseconds=1000)
    )
    clock.advance(1000)
    first = evaluate_and_persist(repo, clock, xid)
    assert first.verdict == "VIOLATION" and first.verdict != "VERIFIED"
    gaps = [f for f in repo.list_findings(xid) if f.kind == "evidence_gap"]
    assert len(gaps) == 1 and forged.id in gaps[0].note and gaps[0].observation_ids == []
    # Forged observation is retained, not deleted.
    assert repo.get_observation(forged.id) is not None
    # Repeat at the same point and at a later time: still exactly one finding.
    evaluate_and_persist(repo, clock, xid)
    clock.advance(500)
    evaluate_and_persist(repo, clock, xid)
    assert len([f for f in repo.list_findings(xid) if f.kind == "evidence_gap"]) == 1
    # The forged id is never a supporting observation.
    support = [f for f in repo.list_findings(xid) if f.kind == "support"]
    assert all(forged.id not in f.observation_ids for f in support)


def test_conflicting_claims_yield_not_assessable_and_one_finding(fresh_run):
    result, repo, clock = fresh_run
    run = result.before
    xid = run.execution_id
    repo.insert_claim(
        ExecutionClaim(
            execution_id=xid,
            reported_status="failure",
            detail={"status": "failure", "reported": False, "detail": "second claim"},
            capture_ts=clock.now(),
            ingestion_seq=0,
            ingestion_ts=clock.now(),
        )
    )
    clock.advance(1000)
    first = evaluate_and_persist(repo, clock, xid)
    assert first.verdict == "VIOLATION"  # verdict unchanged by claims
    assert first.alignment == "NOT_ASSESSABLE"
    evaluate_and_persist(repo, clock, xid)
    clock.advance(500)
    evaluate_and_persist(repo, clock, xid)
    kinds = [f.kind for f in repo.list_findings(xid)]
    assert kinds.count("conflicting_claims") == 1
    assert kinds.count("support") == 1


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", MODULE, *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_cli_runs_and_writes_json(tmp_path):
    before_reports = _reports()
    db, out = tmp_path / "cli.sqlite3", tmp_path / "out.json"
    proc = _run_cli("--db", str(db), "--json", str(out))
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(out.read_text())
    assert data["schema_version"] == SCHEMA_VERSION
    assert data["before"]["current_verdict"]["verdict"] == "VIOLATION"
    assert data["before"]["alignment"]["alignment"] == "OVERCLAIM"
    assert data["after"]["current_verdict"]["verdict"] == "VERIFIED"
    assert data["after"]["alignment"]["alignment"] == "MATCH"
    assert data["comparison"]["equivalence"]["equivalent"] is True
    assert data["comparison"]["fix_evidence"]["status"] == "unverified"
    assert data["evidence_db_path"] == str(db) and db.is_file()
    for word in ("VIOLATION", "OVERCLAIM", "VERIFIED", "MATCH"):
        assert word in proc.stdout
    assert _reports() == before_reports


def test_cli_refuses_existing_db_without_overwrite(tmp_path):
    db = tmp_path / "exists.sqlite3"
    db.write_bytes(b"precious")
    proc = _run_cli("--db", str(db))
    assert proc.returncode != 0
    assert "already exists" in proc.stderr
    assert db.read_bytes() == b"precious"
