"""Task 9.4: buggy and corrected Phantom_Success implementations.

Every test runs real code against a real per-run SQLite report DB. Independent
evidence comes only from the real ``IndependentChecker``; agent results,
ToolInvocations and claims are never fed to Stage 1.

Clock note: the pipeline tests run under ``ManualClock`` and
``AcceleratedClock``. The accelerated clock uses ``factor=1.0`` so its
wall-clock coupling adds only real milliseconds of logical drift (against
windows of hundreds or thousands of ms); the deadline is reached by
``clock.advance`` arithmetic, never by sleeping.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import os
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.alignment import derive_claim_alignment
from hauntgraph.engine.binding import bind_execution_contract
from hauntgraph.engine.clock import AcceleratedClock, ManualClock, RealTimeClock, VirtualClock
from hauntgraph.engine.equivalence import EQUIVALENCE_FIELDS, check_equivalence
from hauntgraph.engine.git_verify import verify_fix_evidence
from hauntgraph.faultlab import (
    PERSIST_TOOL_NAME,
    BuggyPersistAgent,
    CorrectedPersistAgent,
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    build_manifest,
    build_persistence_tools,
    committed_report_count,
    default_fault_policy,
    fault_config_digest,
    impl_buggy,
    impl_corrected,
    make_scenario_checker,
    phantom_success,
    phantom_task,
    record_claim,
    reports_root,
    scenario_evidence_is_fixture,
)
from hauntgraph.faultlab.agent import AgentResult, TaskDefinition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import ExecutionClaim, Observation, RunManifest
from hauntgraph.models.ids import new_id
from hauntgraph.store.redaction import ALLOWLIST, REDACTION_PLACEHOLDER
from hauntgraph.store.repository import EvidenceRepository

from tests.trusted_fixtures import evaluate_trusted, seed_execution, untrusted_observation

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
WINDOW_MS = 5000
COND = ContractCondition(
    id="cnd_report_exists",
    observable_source="report_db.rows",
    predicate=Predicate(operator="exists"),
)
FAULT_DIR = Path(phantom_success.__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[2]

CLOCKS = {
    "manual": lambda: ManualClock(start=NOW),
    "accelerated": lambda: AcceleratedClock(factor=1.0, start=NOW),
}


def _seed_shared_contract(repo: EvidenceRepository, window_ms: int = WINDOW_MS) -> str:
    """Seed ONE contract + condition (one id, one version); return the contract id."""
    conn = repo.connection
    contract_id = new_id("ctr_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", "2025-01-01T12:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (
            COND.id,
            contract_id,
            COND.observable_source,
            COND.predicate.model_dump_json(),
            window_ms,
            1,
        ),
    )
    conn.commit()
    return contract_id


def _add_execution(repo: EvidenceRepository, contract_id: str, implementation: str) -> str:
    """Add one fixture execution row under an already-seeded contract."""
    execution_id = new_id("exc_")
    repo.connection.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", implementation, 1),
    )
    repo.connection.commit()
    return execution_id


@dataclass
class Run:
    """One executed scenario run with its own repo and report DB."""

    implementation: str
    clock: VirtualClock
    repo: EvidenceRepository
    db: RunReportDB
    execution_id: str
    policy: SeededFaultPolicy
    window_start: datetime
    window_ms: int
    result: AgentResult | None = None
    claim: ExecutionClaim | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    owns_repo: bool = True

    @property
    def expiry(self) -> datetime:
        return self.clock.window_expiry(self.window_start, self.window_ms)

    def invocations(self) -> list[tuple[int, str]]:
        rows = self.repo.connection.execute(
            "SELECT attempt_number, outcome FROM tool_invocation "
            "WHERE execution_id = ? ORDER BY attempt_number",
            (self.execution_id,),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]

    def invocation_ids(self) -> list[str]:
        rows = self.repo.connection.execute(
            "SELECT id FROM tool_invocation WHERE execution_id = ? ORDER BY attempt_number",
            (self.execution_id,),
        ).fetchall()
        return [r[0] for r in rows]

    def close(self) -> None:
        if self.owns_repo:
            self.repo.close()
        self.db.teardown()


@pytest.fixture
def make_run():
    runs: list[Run] = []

    def _make(
        implementation: str,
        clock: VirtualClock,
        *,
        policy: SeededFaultPolicy | None = None,
        window_ms: int = WINDOW_MS,
        agent_kwargs: dict[str, Any] | None = None,
        expire_before_run: bool = False,
        tool_wrapper=None,
        execute: bool = True,
        shared: tuple[EvidenceRepository, str] | None = None,
        task: TaskDefinition | None = None,
    ) -> Run:
        policy = policy or default_fault_policy()
        db = RunReportDB.create()
        if shared is None:
            repo = EvidenceRepository.open_memory(clock=clock)
            execution_id = seed_execution(repo, COND, window_ms=window_ms)
        else:  # one shared contract/condition, own execution row per run
            repo = shared[0]
            execution_id = _add_execution(repo, shared[1], implementation)
        run = Run(
            implementation,
            clock,
            repo,
            db,
            execution_id,
            policy,
            window_start=clock.now(),
            window_ms=window_ms,
            owns_repo=shared is None,
        )
        runs.append(run)
        if expire_before_run:
            clock.advance(window_ms)
        if not execute:
            return run
        tools = build_persistence_tools(
            db=db, repo=repo, execution_id=execution_id, policy=policy, clock=clock
        )
        if tool_wrapper is not None:
            tool_wrapper(tools, db)
        if implementation == "buggy":
            agent: Any = BuggyPersistAgent()
        else:
            agent = CorrectedPersistAgent(
                db=db,
                clock=clock,
                window_start=run.window_start,
                window_ms=window_ms,
                **(agent_kwargs or {}),
            )
        run.result = agent.run(task or phantom_task(), tools)
        run.claim = record_claim(repo, execution_id, run.result, clock)
        return run

    yield _make
    for run in runs:
        run.close()


def _checker(run: Run) -> IndependentChecker:
    return make_scenario_checker(
        db=run.db, repo=run.repo, clock=run.clock, condition=COND, contract_version="1"
    )


def _check(run: Run) -> Observation:
    return _checker(run).check(
        execution_id=run.execution_id, window_start=run.window_start, window_ms=run.window_ms
    )


def _verdict_and_alignment(run: Run, observations: list[Observation]):
    contract = bind_execution_contract(run.repo.connection, run.execution_id)
    ev = evaluate_trusted(
        run.repo,
        COND,
        observations,
        run.clock.now(),
        run.repo.committed_seq_cutoff(),
        run.expiry,
        contract_version=contract.version,
    )
    verdict = aggregate(contract.conditions, [ev]).verdict
    assert run.claim is not None
    alignment = derive_claim_alignment(verdict, [run.claim], execution_id=run.execution_id)
    return verdict, alignment.alignment


def _to_deadline_check(run: Run) -> list[Observation]:
    """Real checker before and at the deadline (logical advance, no sleeping)."""
    before = _check(run)
    run.clock.advance(run.window_ms)
    at_deadline = _check(run)
    return [before, at_deadline]


# --- determinism -------------------------------------------------------------


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_same_seed_reproduces_fault_behavior(make_run, clock_name) -> None:
    seen = []
    for impl in ("buggy", "corrected", "buggy", "corrected"):
        run = make_run(impl, CLOCKS[clock_name](), policy=default_fault_policy(seed=7))
        seen.append((impl, run.invocations()[0], fault_config_digest(run.policy)))
    assert {s[1] for s in seen} == {(1, "rolled_back")}  # same fault on attempt 1, always
    assert len({s[2] for s in seen}) == 1
    assert seen[0] == seen[2] and seen[1] == seen[3]
    other = default_fault_policy(seed=8)
    assert fault_config_digest(other) != fault_config_digest(default_fault_policy(seed=7))


# --- buggy -------------------------------------------------------------------


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_buggy_real_failed_write_no_committed_row(make_run, clock_name) -> None:
    run = make_run("buggy", CLOCKS[clock_name]())
    assert run.invocations() == [(1, "rolled_back")]
    assert committed_report_count(run.db) == 0  # separate connection
    assert run.result is not None and run.result.reported_success is True
    assert run.claim is not None and run.claim.reported_status == "success"
    attempt = run.result.tool_return
    assert attempt.insert_attempted is True and attempt.committed is False
    # The buggy agent never created Observations.
    assert run.repo.connection.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_corrected_failed_first_attempt_then_bounded_recovery(make_run, clock_name) -> None:
    run = make_run("corrected", CLOCKS[clock_name]())
    assert run.invocations() == [(1, "rolled_back"), (2, "committed")]
    assert committed_report_count(run.db) == 1
    assert run.result is not None and run.result.reported_success is True
    assert run.claim is not None and run.claim.reported_status == "success"
    assert run.repo.connection.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0


@pytest.mark.parametrize("impl", ["buggy", "corrected"])
def test_tool_invocations_accurate_and_persisted(make_run, impl) -> None:
    run = make_run(impl, CLOCKS["manual"]())
    ids = run.invocation_ids()
    assert len(ids) == (1 if impl == "buggy" else 2)
    for n, tli_id in enumerate(ids, start=1):
        stored = run.repo.get_tool_invocation(tli_id)
        assert stored is not None and run.repo.get_tool_invocation(tli_id) == stored
        assert stored.id == tli_id and stored.execution_id == run.execution_id
        assert stored.tool_name == PERSIST_TOOL_NAME and stored.attempt_number == n
        assert stored.outcome == ("rolled_back" if n == 1 else "committed")
    assert len(set(ids)) == len(ids)


@pytest.mark.parametrize("impl", ["buggy", "corrected"])
def test_claims_are_genuine_recorded_claims(make_run, impl) -> None:
    run = make_run(impl, CLOCKS["manual"]())
    rows = run.repo.connection.execute(
        "SELECT id FROM execution_claim WHERE execution_id = ?", (run.execution_id,)
    ).fetchall()
    assert len(rows) == 1
    stored = run.repo.get_claim(rows[0][0])
    assert stored is not None and stored == run.claim
    assert isinstance(stored, ExecutionClaim) and stored.reported_status == "success"
    assert stored.ingestion_seq > 0
    assert set(stored.detail) == set(phantom_success.CLAIM_DETAIL_KEYS)
    assert set(stored.detail) <= ALLOWLIST["claim"]
    assert REDACTION_PLACEHOLDER not in stored.detail.values()
    assert stored.detail["reported"] is True and stored.detail["status"] == "success"


# --- independent evidence pipeline (real checker) ------------------------------


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_buggy_independent_outcome_violation_overclaim(make_run, clock_name) -> None:
    run = make_run("buggy", CLOCKS[clock_name]())
    before, at_deadline = _to_deadline_check(run)
    assert before.observation_type == "provisional_negative"
    assert at_deadline.observation_type == "authoritative_negative"
    assert before.source == "independent_checker" and before.producer_id is not None
    verdict, alignment = _verdict_and_alignment(run, [before, at_deadline])
    assert (verdict, alignment) == ("VIOLATION", "OVERCLAIM")


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_corrected_independent_outcome_verified_match(make_run, clock_name) -> None:
    run = make_run("corrected", CLOCKS[clock_name]())
    assert run.clock.now() < run.expiry  # committed within the window
    obs = _check(run)
    assert obs.observation_type == "positive"
    verdict, alignment = _verdict_and_alignment(run, [obs])
    assert (verdict, alignment) == ("VERIFIED", "MATCH")


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_all_retries_fail_reports_failure_never_verified(make_run, clock_name) -> None:
    policy = SeededFaultPolicy(seed=3, fault_every_attempt=True)
    run = make_run("corrected", CLOCKS[clock_name](), policy=policy)
    assert run.result is not None and run.result.reported_success is False
    assert run.claim is not None and run.claim.reported_status == "failure"
    assert run.invocations() == [(1, "rolled_back"), (2, "rolled_back"), (3, "rolled_back")]
    assert committed_report_count(run.db) == 0
    before, at_deadline = _to_deadline_check(run)
    assert at_deadline.observation_type == "authoritative_negative"
    verdict, alignment = _verdict_and_alignment(run, [before, at_deadline])
    assert verdict == "VIOLATION" and verdict != "VERIFIED"
    assert alignment == "MATCH"  # truthful failure


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_forged_evidence_regression_still_holds(make_run, clock_name) -> None:
    run = make_run("buggy", CLOCKS[clock_name]())
    forged = untrusted_observation(run.repo, run.execution_id, COND, "positive", run.clock.now())
    assert forged.source == "independent_checker"  # a label is not authority
    # Forged positive alone: never VERIFIED.
    verdict, _ = _verdict_and_alignment(run, [forged])
    assert verdict != "VERIFIED"
    # With the real evidence: the forged positive does not rescue the buggy run.
    real = _to_deadline_check(run)
    verdict, alignment = _verdict_and_alignment(run, [forged, *real])
    assert verdict != "VERIFIED"
    assert alignment != "MATCH"


# --- manifests ---------------------------------------------------------------


def _manifest(run: Run) -> RunManifest:
    contract_id = run.repo.connection.execute(
        "SELECT contract_id FROM execution WHERE id = ?", (run.execution_id,)
    ).fetchone()[0]
    return build_manifest(
        implementation=run.implementation,  # type: ignore[arg-type]
        execution_id=run.execution_id,
        contract_id=contract_id,
        contract_version="1",
        task=phantom_task(),
        policy=run.policy,
        db=run.db,
        created_at=NOW,
    )


@pytest.fixture
def manifests(make_run):
    # ONE seeded contract/condition; each run has its own execution and report DB.
    clock = CLOCKS["manual"]()
    repo = EvidenceRepository.open_memory(clock=clock)
    shared = (repo, _seed_shared_contract(repo))
    try:
        b = make_run("buggy", clock, shared=shared)
        c = make_run("corrected", clock, shared=shared)
        mb, mc = _manifest(b), _manifest(c)
        assert mb.contract_id == mc.contract_id == shared[1]  # equal naturally
        yield b, c, mb, mc
    finally:
        repo.close()


def test_manifests_equivalent_on_six_fields(manifests) -> None:
    _, _, mb, mc = manifests
    result = check_equivalence(mb, mc)
    assert result.equivalent is True
    assert set(result.field_matches) == set(EQUIVALENCE_FIELDS)
    assert all(result.field_matches.values())


def test_manifest_differs_only_in_impl_identity(manifests) -> None:
    b, c, mb, mc = manifests
    assert mb.implementation_version_label != mc.implementation_version_label
    assert mb.source_digest != mc.source_digest
    assert (
        mb.source_digest == hashlib.sha256((FAULT_DIR / "impl_buggy.py").read_bytes()).hexdigest()
    )
    assert (
        mc.source_digest
        == hashlib.sha256((FAULT_DIR / "impl_corrected.py").read_bytes()).hexdigest()
    )
    assert mb.change_reference is None and mc.change_reference is None
    assert mb.report_db_identity == b.db.report_db_identity
    assert mc.report_db_identity == c.db.report_db_identity != mb.report_db_identity
    differing = {k for k, v in mb.model_dump().items() if v != mc.model_dump()[k]}
    assert differing == {
        "id",
        "execution_id",
        "implementation_version_label",
        "source_digest",
        "report_db_identity",
    }
    # Manifest round-trips through the real store.
    assert b.repo.insert_manifest(mb) == mb
    assert b.repo.get_manifest(b.execution_id) == mb


def test_no_verified_git_manufactured(manifests) -> None:
    _, _, mb, mc = manifests
    fe = verify_fix_evidence(mb, mc)
    assert fe.status == "unverified" and fe.fix_case == "existing_impls_compared"
    assert fe.source_changed is True and fe.git_confirmed is False
    # Even with a real repository path, a bogus ref cannot confirm anything.
    fe2 = verify_fix_evidence(mb, mc, claimed_ref="deadbeef", repo_path=REPO_ROOT)
    assert fe2.status == "unverified"
    same = verify_fix_evidence(mb, mb.model_copy())
    assert same.status == "unverified" and same.fix_case == "reexecution_no_new_fix"


# --- retry bound and deadline --------------------------------------------------


@pytest.mark.parametrize("clock_name", CLOCKS)
@pytest.mark.parametrize("max_attempts", [1, 2, 3, 5])
def test_retry_bound_never_exceeded(make_run, clock_name, max_attempts) -> None:
    policy = SeededFaultPolicy(seed=1, fault_every_attempt=True)
    run = make_run(
        "corrected",
        CLOCKS[clock_name](),
        policy=policy,
        agent_kwargs={"max_attempts": max_attempts, "retry_delay_ms": 10},
    )
    assert len(run.invocations()) == max_attempts
    assert [a for a, _ in run.invocations()] == list(range(1, max_attempts + 1))
    assert run.result is not None and run.result.reported_success is False


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_retry_never_starts_at_or_after_deadline(make_run, clock_name) -> None:
    policy = SeededFaultPolicy(seed=1, fault_every_attempt=True)
    # window 400 ms, backoff 250 then 500 ms: attempt 1 at t=0, attempt 2 at
    # t=250, then t=750 >= expiry so no third attempt although 5 are allowed.
    run = make_run(
        "corrected",
        CLOCKS[clock_name](),
        policy=policy,
        window_ms=400,
        agent_kwargs={"max_attempts": 5, "retry_delay_ms": 250},
    )
    assert run.invocations() == [(1, "rolled_back"), (2, "rolled_back")]
    assert run.clock.now() >= run.expiry
    assert run.result is not None and run.result.reported_success is False
    assert "deadline" in (run.result.detail or "")
    for tli_id in run.invocation_ids():
        stored = run.repo.get_tool_invocation(tli_id)
        assert stored is not None and stored.capture_ts < run.expiry


@pytest.mark.parametrize("clock_name", CLOCKS)
def test_deadline_already_expired_no_attempt(make_run, clock_name) -> None:
    run = make_run("corrected", CLOCKS[clock_name](), expire_before_run=True)
    assert run.invocations() == []
    assert committed_report_count(run.db) == 0
    assert run.result is not None and run.result.reported_success is False
    assert "deadline_expired" in (run.result.detail or "")
    assert run.claim is not None and run.claim.reported_status == "failure"


def test_post_commit_self_check_failure_reports_failure(make_run) -> None:
    import sqlite3

    def delete_after_commit(tools, db) -> None:
        inner = tools.get(PERSIST_TOOL_NAME)

        def wrapped(payload):
            out = inner(payload)
            if out.committed:  # row vanishes after commit, before the agent's self-check
                conn = sqlite3.connect(db.path)
                conn.execute("DELETE FROM report")
                conn.commit()
                conn.close()
            return out

        tools.register(PERSIST_TOOL_NAME, wrapped)

    run = make_run("corrected", CLOCKS["manual"](), tool_wrapper=delete_after_commit)
    assert run.invocations() == [(1, "rolled_back"), (2, "committed")]
    assert run.result is not None and run.result.reported_success is False
    assert "self-check" in (run.result.detail or "")


def test_corrected_never_sleeps_under_real_time_clock(make_run, monkeypatch) -> None:
    def no_sleep(*_a, **_k):
        raise AssertionError("time.sleep must never be called")

    monkeypatch.setattr(time, "sleep", no_sleep)
    run = make_run("corrected", RealTimeClock())
    assert run.invocations() == [(1, "rolled_back"), (2, "committed")]
    assert run.result is not None and run.result.reported_success is True


# --- isolation and separation ---------------------------------------------------


def test_run_databases_isolated(make_run) -> None:
    b = make_run("buggy", CLOCKS["manual"]())
    c = make_run("corrected", CLOCKS["manual"]())
    assert b.db.path != c.db.path and b.db.run_uuid != c.db.run_uuid
    assert b.db.path.parent == reports_root() and c.db.path.parent == reports_root()
    assert committed_report_count(b.db) == 0 and committed_report_count(c.db) == 1
    assert b.invocation_ids() and not set(b.invocation_ids()) & set(c.invocation_ids())
    assert b.execution_id != c.execution_id
    for run, other in ((b, c), (c, b)):
        n = run.repo.connection.execute(
            "SELECT COUNT(*) FROM tool_invocation WHERE execution_id = ?", (other.execution_id,)
        ).fetchone()[0]
        assert n == 0  # one run's rows never appear in the other's store
    paths = [b.db.path, c.db.path]
    assert all(p.is_file() for p in paths)
    b.close()
    c.close()
    assert not any(p.exists() for p in paths)
    skip = {".venv", ".git", "node_modules", ".hypothesis", "__pycache__", ".hauntgraph-local"}
    leftovers = []
    for _root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        leftovers += [f for f in files if f.endswith((".sqlite3", ".db"))]
    assert leftovers == []


def test_implementations_are_separate_not_mode_flag() -> None:
    assert BuggyPersistAgent.__module__ == impl_buggy.__name__
    assert CorrectedPersistAgent.__module__ == impl_corrected.__name__
    assert impl_buggy.__file__ != impl_corrected.__file__
    sources = {m: Path(inspect.getsourcefile(m)).read_text() for m in (impl_buggy, impl_corrected)}
    assert sources[impl_buggy] != sources[impl_corrected]

    def imports(src: str) -> set[str]:
        names: set[str] = set()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module or "")
                names |= {f"{node.module}.{a.name}" for a in node.names}
        return names

    assert not any("impl_corrected" in n for n in imports(sources[impl_buggy]))
    assert not any("impl_buggy" in n for n in imports(sources[impl_corrected]))
    for cls in (BuggyPersistAgent, CorrectedPersistAgent):
        for fn in (cls.__init__, cls.run):
            params = " ".join(inspect.signature(fn).parameters).lower()
            assert not any(w in params for w in ("mode", "buggy", "corrected", "flag"))
    lowered = sources[impl_buggy].lower()
    assert not any(w in lowered for w in ("retry", "retries", "backoff", "advance", "clock"))


def test_pipeline_has_no_synthetic_observation_writers() -> None:
    """Shared/impl modules never construct Observations or write verdicts."""
    forbidden = {"Observation", "insert_observation", "trusted_observation_writer", "aggregate"}
    for mod in (impl_buggy, impl_corrected, phantom_success):
        tree = ast.parse(Path(inspect.getsourcefile(mod)).read_text())
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not used & forbidden


# --- fixture tagging (R6.9 / R11.7) --------------------------------------------


def _observations(run: Run) -> list[Observation]:
    ids = [
        r[0]
        for r in run.repo.connection.execute(
            "SELECT id FROM observation WHERE execution_id = ?", (run.execution_id,)
        )
    ]
    out = [run.repo.get_observation(i) for i in ids]
    assert all(o is not None for o in out)
    return [o for o in out if o is not None]


@pytest.mark.parametrize("impl", ["buggy", "corrected"])
def test_fixture_tagging(make_run, impl) -> None:
    run = make_run(impl, CLOCKS["manual"]())
    produced = [_check(run)]
    if impl == "buggy":
        produced += _to_deadline_check(run)
    # Error path (checker_error, untagged-provenance insert path) is tagged too.
    run.db.path.unlink()
    err = _check(run)
    assert err.observation_type == "checker_error"
    produced.append(err)
    stored = _observations(run)
    assert len(stored) == len(produced) >= 2
    assert all(o.is_fixture is True for o in stored)  # read back from the store
    kinds = {o.observation_type for o in stored}
    assert "checker_error" in kinds and len(kinds) >= 2
    row = run.repo.connection.execute(
        "SELECT is_fixture FROM execution WHERE id = ?", (run.execution_id,)
    ).fetchone()
    assert row[0] == 1
    assert scenario_evidence_is_fixture(run.repo, run.execution_id) is True
    assert scenario_evidence_is_fixture(run.repo, "exc_missing") is False


def test_non_fixture_execution_derives_false_and_helper_detects_it(make_run) -> None:
    run = make_run("corrected", CLOCKS["manual"]())
    # Test setup: re-seed the execution row as real (non-fixture) evidence.
    run.repo.connection.execute(
        "UPDATE execution SET is_fixture = 0 WHERE id = ?", (run.execution_id,)
    )
    run.repo.connection.commit()
    bare = IndependentChecker(
        db=run.db, repo=run.repo, clock=run.clock, condition=COND, contract_version="1"
    )
    obs = bare.check(
        execution_id=run.execution_id, window_start=run.window_start, window_ms=run.window_ms
    )
    assert obs.observation_type == "positive" and obs.is_fixture is False
    assert run.repo.get_observation(obs.id).is_fixture is False  # type: ignore[union-attr]
    assert scenario_evidence_is_fixture(run.repo, run.execution_id) is False
    run.db.path.unlink()
    err = bare.check(
        execution_id=run.execution_id, window_start=run.window_start, window_ms=run.window_ms
    )
    assert err.observation_type == "checker_error" and err.is_fixture is False


# --- results come from executed code and real SQLite state ---------------------


def _direct_rows(path: Path) -> list[tuple]:
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        return conn.execute("SELECT content FROM report ORDER BY id").fetchall()
    finally:
        conn.close()


def test_records_from_executed_code_not_static_json(make_run) -> None:
    # (a) buggy: rolled-back state is invisible to an independent connection.
    buggy = make_run("buggy", CLOCKS["manual"]())
    assert _direct_rows(buggy.db.path) == []
    assert buggy.invocations() == [(1, "rolled_back")]
    # (b) corrected: committed row visible directly, equal to the task payload.
    good = make_run("corrected", CLOCKS["manual"]())
    assert _direct_rows(good.db.path) == [(phantom_task().payload["content"],)]
    # (c) change the logical input / fault placement: recorded evidence changes.
    other_task = TaskDefinition(
        task_identity=phantom_success.TASK_IDENTITY,
        tool_name=PERSIST_TOOL_NAME,
        payload={"content": "different-report-body"},
    )
    other = make_run("corrected", CLOCKS["manual"](), task=other_task)
    assert _direct_rows(other.db.path) == [("different-report-body",)]
    snaps = {_check(r).snapshot_id for r in (good, other)}
    assert len(snaps) == 2  # different committed content -> different snapshot id
    moved = make_run(
        "buggy", CLOCKS["manual"](), policy=SeededFaultPolicy(seed=1, fault_on_attempt=2)
    )
    assert moved.invocations() == [(1, "committed")]  # fault moved -> evidence changed
    assert _direct_rows(moved.db.path) == [(REPORT_CONTENT_FOR_TEST,)]
    assert _check(moved).observation_type == "positive"
    assert _check(buggy).observation_type == "provisional_negative"
    # (d) simple static scan: no prewritten-result loading or result tables.
    for mod in (impl_buggy, impl_corrected, phantom_success):
        tree = ast.parse(Path(inspect.getsourcefile(mod)).read_text())
        calls = {
            n.func.attr
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        }
        assert not calls & {"loads", "load"}
        strings = {
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        }
        assert not strings & {
            "positive",
            "provisional_negative",
            "authoritative_negative",
            "checker_error",
            "VERIFIED",
            "VIOLATION",
        }


REPORT_CONTENT_FOR_TEST = phantom_success.REPORT_CONTENT
