"""Task 7.2 — Claim_Alignment derivation (after and independent of the verdict).

Covers the alignment table, order independence, conflicting-claims finding
creation + persistence, no fabricated claims, append-only alignment history,
the one-way claim -> verdict isolation guarantees, and real independent-checker
integration (buggy failed persistence -> OVERCLAIM, verified success -> MATCH).
"""

from __future__ import annotations

import ast
import inspect
import itertools
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hauntgraph.engine import aggregation, alignment, stage1
from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.alignment import (
    ClaimExecutionMismatchError,
    derive_claim_alignment,
    select_latest_alignment,
)
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.history import VerdictHistoryWriter
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import ClaimAlignmentRecord, ExecutionClaim, VerificationFinding
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given
from hypothesis import strategies as st

from tests.trusted_fixtures import (
    evaluate_trusted,
    seed_execution,
    trusted_observation,
    untrusted_observation,
)

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(seconds=10)
OPEN = NOW + timedelta(seconds=5)
EXPIRED = NOW - timedelta(seconds=1)
VERDICTS = ["VERIFIED", "VIOLATION", "PENDING", "INCONCLUSIVE"]
STATUSES = ["success", "failure", "unknown", "non_terminal"]
COND = ContractCondition(
    id="cnd_target", observable_source="report_db.rows", predicate=Predicate(operator="exists")
)


def _claim(status: str, execution_id: str = "exc_1", claim_id: str | None = None) -> ExecutionClaim:
    kw = {"id": claim_id} if claim_id else {}
    return ExecutionClaim(
        execution_id=execution_id,
        reported_status=status,
        capture_ts=NOW,
        ingestion_seq=1,
        ingestion_ts=NOW,
        **kw,
    )


# --- alignment table ---------------------------------------------------------

_TABLE = {
    ("success", "VERIFIED"): "MATCH",
    ("failure", "VIOLATION"): "MATCH",
    ("success", "VIOLATION"): "OVERCLAIM",
    ("failure", "VERIFIED"): "UNDERCLAIM",
}


@pytest.mark.parametrize("verdict", VERDICTS)
@pytest.mark.parametrize("status", STATUSES)
def test_claim_alignment_table(status, verdict) -> None:
    expected = _TABLE.get((status, verdict), "NOT_ASSESSABLE")
    result = derive_claim_alignment(verdict, [_claim(status)])
    assert result.alignment == expected
    assert result.conflicting_claims_finding is None


@pytest.mark.parametrize("verdict", VERDICTS)
def test_no_claims_is_not_assessable_and_nothing_fabricated(verdict) -> None:
    result = derive_claim_alignment(verdict, [])
    assert result.alignment == "NOT_ASSESSABLE" and result.conflicting_claims_finding is None


@pytest.mark.parametrize("verdict", VERDICTS)
def test_only_non_terminal_or_unknown_claims_not_assessable(verdict) -> None:
    claims = [_claim("unknown"), _claim("non_terminal")]
    assert derive_claim_alignment(verdict, claims).alignment == "NOT_ASSESSABLE"


def test_unrecognized_status_is_treated_as_non_terminal() -> None:
    odd = ExecutionClaim.model_construct(
        id="clm_odd", execution_id="exc_1", reported_status="maybe", detail={}
    )
    assert derive_claim_alignment("VERIFIED", [odd]).alignment == "NOT_ASSESSABLE"
    assert derive_claim_alignment("VERIFIED", [odd, _claim("success")]).alignment == "MATCH"


@pytest.mark.parametrize(
    ("statuses", "verdict", "expected"),
    [
        (["success", "non_terminal"], "VERIFIED", "MATCH"),
        (["unknown", "success"], "VIOLATION", "OVERCLAIM"),
        (["failure", "unknown"], "VIOLATION", "MATCH"),
        (["non_terminal", "failure"], "VERIFIED", "UNDERCLAIM"),
        (["success", "success"], "VERIFIED", "MATCH"),  # duplicates of one terminal status
    ],
)
def test_mixed_claims_single_terminal_status_wins(statuses, verdict, expected) -> None:
    result = derive_claim_alignment(verdict, [_claim(s) for s in statuses])
    assert result.alignment == expected and result.conflicting_claims_finding is None


# --- conflicting terminal claims ---------------------------------------------


@pytest.mark.parametrize("verdict", VERDICTS)
def test_conflicting_claims_both_orders_same_result(verdict) -> None:
    s, f = _claim("success", claim_id="clm_b"), _claim("failure", claim_id="clm_a")
    r1 = derive_claim_alignment(verdict, [s, f])
    r2 = derive_claim_alignment(verdict, [f, s])
    assert r1.alignment == r2.alignment == "NOT_ASSESSABLE"
    f1, f2 = r1.conflicting_claims_finding, r2.conflicting_claims_finding
    assert f1 is not None and f2 is not None
    content = lambda x: x.model_dump(exclude={"id"})  # noqa: E731
    assert content(f1) == content(f2)
    assert f1.kind == "conflicting_claims" and f1.condition_id is None
    assert f1.observation_ids == [] and f1.classification == "Deterministic_Finding"
    assert f1.execution_id == "exc_1"
    assert f1.note == "conflicting terminal claims: clm_a=failure, clm_b=success"


def test_conflicting_claims_with_extra_non_terminal_claims() -> None:
    claims = [_claim("success"), _claim("non_terminal"), _claim("failure"), _claim("unknown")]
    r = derive_claim_alignment("VERIFIED", claims)
    assert r.alignment == "NOT_ASSESSABLE" and r.conflicting_claims_finding is not None
    assert "non_terminal" not in r.conflicting_claims_finding.note


@given(st.lists(st.sampled_from(STATUSES), max_size=6), st.sampled_from(VERDICTS), st.data())
def test_alignment_independent_of_claim_order_property(statuses, verdict, data) -> None:
    """**Validates: Requirements 4.1, 4.2**"""
    claims = [_claim(s, claim_id=f"clm_{i:02d}") for i, s in enumerate(statuses)]
    base = derive_claim_alignment(verdict, claims)
    shuffled = data.draw(st.permutations(claims))
    other = derive_claim_alignment(verdict, shuffled)
    assert other.alignment == base.alignment
    a, b = base.conflicting_claims_finding, other.conflicting_claims_finding
    assert (a is None) == (b is None)
    if a is not None and b is not None:
        assert a.model_dump(exclude={"id"}) == b.model_dump(exclude={"id"})


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_all_permutations_of_three_claims_agree(order) -> None:
    claims = [_claim("success", claim_id="clm_1"), _claim("failure", claim_id="clm_2")]
    claims.append(_claim("unknown", claim_id="clm_3"))
    assert (
        derive_claim_alignment("VIOLATION", [claims[i] for i in order]).alignment
        == "NOT_ASSESSABLE"
    )


def test_wrong_execution_claims_rejected() -> None:
    with pytest.raises(ClaimExecutionMismatchError):
        derive_claim_alignment("VERIFIED", [_claim("success", "exc_1"), _claim("success", "exc_2")])
    with pytest.raises(ClaimExecutionMismatchError):
        derive_claim_alignment("VERIFIED", [_claim("success", "exc_1")], execution_id="exc_2")
    ok = derive_claim_alignment("VERIFIED", [_claim("success", "exc_1")], execution_id="exc_1")
    assert ok.alignment == "MATCH"


# --- repository: persistence of the finding, no fabricated claims ------------


@pytest.fixture
def env():
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
    exe = seed_execution(repo, COND)
    yield repo, exe
    repo.close()


def _count(repo, table: str) -> int:
    return repo.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608


def test_conflicting_claims_finding_persists_and_round_trips(env) -> None:
    repo, exe = env
    s = repo.insert_claim(_claim("success", exe))
    f = repo.insert_claim(_claim("failure", exe))
    result = derive_claim_alignment("VERIFIED", [s, f])
    finding = result.conflicting_claims_finding
    assert finding is not None
    assert _count(repo, "verification_finding") == 0  # derivation is pure
    repo.insert_finding(finding)
    got = repo.get_finding(finding.id)
    assert got == finding
    assert got.kind == "conflicting_claims" and got.condition_id is None
    assert got.observation_ids == [] and got.classification == "Deterministic_Finding"
    assert s.id in got.note and f.id in got.note
    assert repo.get_finding(finding.id) == got  # stable on re-read
    assert repo.get_finding("fnd_missing") is None


def test_get_finding_returns_observation_links_in_order(env) -> None:
    repo, exe = env
    o1 = untrusted_observation(repo, exe, COND, "positive", EARLIER)
    o2 = untrusted_observation(repo, exe, COND, "provisional_negative", EARLIER)
    finding = VerificationFinding(
        execution_id=exe,
        condition_id=COND.id,
        observation_ids=[o2.id, o1.id],
        kind="conflict",
        classification="Deterministic_Finding",
        note="n",
    )
    repo.insert_finding(finding)
    assert repo.get_finding(finding.id) == finding


def test_derive_creates_no_claim_records(env) -> None:
    repo, exe = env
    assert derive_claim_alignment("VIOLATION", []).alignment == "NOT_ASSESSABLE"
    assert _count(repo, "execution_claim") == 0
    repo.insert_claim(_claim("success", exe))
    repo.insert_claim(_claim("failure", exe))
    stored = [
        c
        for (cid,) in repo.connection.execute("SELECT id FROM execution_claim").fetchall()
        if (c := repo.get_claim(cid))
    ]
    before = _count(repo, "execution_claim")
    derive_claim_alignment("PENDING", stored)
    derive_claim_alignment("VERIFIED", stored[:1])
    assert _count(repo, "execution_claim") == before == 2
    assert _count(repo, "verification_finding") == 0


# --- append-only alignment history -------------------------------------------


def _alignment_rows(repo, exe) -> list[tuple]:
    return [
        tuple(r)
        for r in repo.connection.execute(
            "SELECT id, execution_id, alignment, recorded_at FROM claim_alignment "
            "WHERE execution_id = ? ORDER BY recorded_at, id",
            (exe,),
        )
    ]


def test_alignment_history_is_append_only_and_latest_changes(env) -> None:
    repo, exe = env
    clock = ManualClock(start=NOW)
    writer = VerdictHistoryWriter(repo.connection, clock)
    first = writer.append_alignment(exe, "OVERCLAIM")
    rows1 = _alignment_rows(repo, exe)
    assert [r[2] for r in rows1] == ["OVERCLAIM"]

    clock.advance(1000)
    second = writer.append_alignment(exe, "MATCH")
    rows2 = _alignment_rows(repo, exe)
    assert rows2[0] == rows1[0]  # earlier row untouched
    assert [r[2] for r in rows2] == ["OVERCLAIM", "MATCH"]
    assert select_latest_alignment([first, second]) == second
    assert select_latest_alignment([second, first]) == second

    # the stored rows reproduce the same current selection
    stored = [
        ClaimAlignmentRecord(
            id=i, execution_id=e, alignment=a, recorded_at=datetime.fromisoformat(t)
        )
        for i, e, a, t in rows2
    ]
    assert select_latest_alignment(stored).alignment == "MATCH"


def test_latest_alignment_ties_break_on_ulid_and_empty_is_none() -> None:
    a = ClaimAlignmentRecord(id="aln_01", execution_id="e", alignment="MATCH", recorded_at=NOW)
    b = ClaimAlignmentRecord(id="aln_02", execution_id="e", alignment="UNDERCLAIM", recorded_at=NOW)
    assert select_latest_alignment([b, a]) == b
    assert select_latest_alignment([]) is None


# --- verdict independence of claims (real Stage 1 + aggregate) ---------------


def _verdict(repo, observations, window) -> str:
    ev = evaluate_trusted(
        repo, COND, observations, NOW, repo.committed_seq_cutoff(), window, contract_version="1"
    )
    return aggregate([COND], [ev]).verdict


def test_verdict_functions_have_no_claim_parameter() -> None:
    for fn in (evaluate_condition, aggregate):
        names = " ".join(inspect.signature(fn).parameters)
        assert "claim" not in names and "alignment" not in names


@pytest.mark.parametrize(
    ("otype", "window", "expected"),
    [
        ("positive", OPEN, "VERIFIED"),
        ("authoritative_negative", OPEN, "VIOLATION"),
        ("provisional_negative", OPEN, "PENDING"),
        ("provisional_negative", EXPIRED, "INCONCLUSIVE"),
    ],
)
def test_verdict_independent_of_claim(env, otype, window, expected) -> None:
    repo, exe = env
    obs = [trusted_observation(repo, exe, COND, otype, EARLIER)]
    baseline = _verdict(repo, obs, window)
    assert baseline == expected  # no claims at all

    seen = [baseline]
    s = repo.insert_claim(_claim("success", exe))
    seen.append(_verdict(repo, obs, window))  # success claim added
    f = repo.insert_claim(_claim("failure", exe))
    seen.append(_verdict(repo, obs, window))  # conflicting claims added
    repo.insert_claim(_claim("non_terminal", exe))
    seen.append(_verdict(repo, obs, window))  # non-terminal added
    repo.connection.execute("DELETE FROM execution_claim WHERE id = ?", (s.id,))
    repo.connection.commit()
    seen.append(_verdict(repo, obs, window))  # a claim removed ("changed")
    repo.connection.execute("DELETE FROM execution_claim")
    repo.connection.commit()
    seen.append(_verdict(repo, obs, window))  # all claims removed
    assert set(seen) == {expected}
    assert f.id  # silence unused


def test_alignment_modules_are_one_way_isolated() -> None:
    def imported(mod) -> set[str]:
        tree = ast.parse(Path(inspect.getsourcefile(mod)).read_text())
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module or "")
                names |= {f"{node.module}.{a.name}" for a in node.names}
        return names

    for mod in (stage1, aggregation):
        assert not any("alignment" in n for n in imported(mod))
    assert not any(n.endswith(("stage1", "aggregation")) for n in imported(alignment))


def test_alignment_never_creates_observations_or_trusted_evidence() -> None:
    tree = ast.parse(Path(inspect.getsourcefile(alignment)).read_text())
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    forbidden = {
        "Observation",
        "insert_observation",
        "trusted_observation_writer",
        "insert_checker_observation",
        "TrustedObservationWriter",
        "EvidenceRepository",
        "insert_claim",
    }
    assert not (used & forbidden)
    imports = {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert not any("store" in m or "faultlab" in m for m in imports)


# --- real independent-checker integration ------------------------------------


def _real_run(*, committed: bool, reported: str):
    """Run a real persistence attempt + real checker at the deadline/commit; return results."""
    clock = ManualClock(start=NOW)
    cond = COND
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        try:
            exe = seed_execution(repo, cond)
            start = clock.now()
            expiry = clock.window_expiry(start, 5000)
            attempt = execute_persistence_attempt(
                db=db,
                repo=repo,
                execution_id=exe,
                attempt_number=1,
                policy=SeededFaultPolicy(enabled=not committed),
                clock=clock,
            )
            assert attempt.committed is committed
            clock.advance(5000 if not committed else 1000)
            checker = IndependentChecker(
                db=db, repo=repo, clock=clock, condition=cond, contract_version="1"
            )
            obs = checker.check(execution_id=exe, window_start=start, window_ms=5000)
            claim = repo.insert_claim(_claim(reported, exe))
            ev = evaluate_trusted(
                repo, cond, [obs], clock.now(), repo.committed_seq_cutoff(), expiry
            )
            verdict = aggregate([cond], [ev]).verdict
            return obs, verdict, derive_claim_alignment(verdict, [claim], execution_id=exe)
        finally:
            repo.close()


def test_buggy_failed_persistence_with_success_claim_is_overclaim() -> None:
    obs, verdict, result = _real_run(committed=False, reported="success")
    assert obs.observation_type == "authoritative_negative"
    assert verdict == "VIOLATION" and result.alignment == "OVERCLAIM"


def test_independently_verified_success_with_success_claim_is_match() -> None:
    obs, verdict, result = _real_run(committed=True, reported="success")
    assert obs.observation_type == "positive"
    assert verdict == "VERIFIED" and result.alignment == "MATCH"


def test_failure_claim_with_verified_success_is_underclaim() -> None:
    _, verdict, result = _real_run(committed=True, reported="failure")
    assert verdict == "VERIFIED" and result.alignment == "UNDERCLAIM"


def test_failure_claim_with_deadline_violation_is_match() -> None:
    _, verdict, result = _real_run(committed=False, reported="failure")
    assert verdict == "VIOLATION" and result.alignment == "MATCH"


@pytest.mark.parametrize("otype", ["positive", "authoritative_negative"])
def test_forged_terminal_evidence_with_success_claim_is_not_assessable(env, otype) -> None:
    repo, exe = env
    forged = untrusted_observation(repo, exe, COND, otype, EARLIER)
    assert forged.source == "independent_checker"
    claim = repo.insert_claim(_claim("success", exe))
    for window in (OPEN, EXPIRED):
        verdict = _verdict(repo, [forged], window)
        assert verdict not in ("VERIFIED", "VIOLATION")
        assert derive_claim_alignment(verdict, [claim]).alignment == "NOT_ASSESSABLE"
