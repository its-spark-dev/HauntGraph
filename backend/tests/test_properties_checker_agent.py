"""Task 11.1 property tests: independent observations vs agent claims (P-H).

Runs the REAL buggy and corrected agents against REAL file-backed SQLite report
databases, the REAL IndependentChecker and the REAL evaluation path. Invariants:

* the checker's observation types and snapshot ids depend ONLY on committed
  report-DB state (compared with a direct ``sqlite3`` read), never on the agent's
  claim: inserting an extra random claim between two reads changes nothing;
* the corrected agent never reports success unless a committed row exists;
* no attempt starts at/after the logical deadline, attempts <= max_attempts, and
  the attempt trace equals an independent model of the retry loop;
* the independent verdict is VERIFIED iff a matching committed row existed within
  the window; the buggy agent under the first-write fault is always
  VIOLATION / OVERCLAIM at the deadline;
* identical seed and configuration give identical results (design Property 24).

Example count: 40 (not 100) because every example creates and tears down real
SQLite files (report DB per run, twice for the determinism comparison). This is
the only property file allowed below 100 examples.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta

from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.faultlab import (
    BuggyPersistAgent,
    CorrectedPersistAgent,
    RunReportDB,
    SeededFaultPolicy,
    build_persistence_tools,
    make_scenario_checker,
    record_claim,
    reports_root,
)
from hauntgraph.faultlab.agent import TaskDefinition
from hauntgraph.faultlab.fault import PERSIST_TOOL_NAME
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.evidence import ExecutionClaim
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given
from hypothesis import strategies as st

from tests.hypothesis_strategies import T0, alignment_oracle, claim_status_st, prop_settings


@dataclass(frozen=True)
class Params:
    implementation: str
    seed: int
    content: str
    equals_mode: str  # exists | equals_same | equals_other
    window_ms: int
    max_attempts: int
    retry_delay_ms: int
    fault_on_attempt: int
    fault_every_attempt: bool
    extra_claim: str


@st.composite
def params_st(draw) -> Params:
    impl = draw(st.sampled_from(("buggy", "corrected")))
    corrected = impl == "corrected"
    return Params(
        implementation=impl,
        seed=draw(st.integers(0, 10**6)),
        content=draw(st.text(min_size=1, max_size=30)),
        equals_mode=draw(st.sampled_from(("exists", "equals_same", "equals_other"))),
        window_ms=draw(st.sampled_from((1000, 2000, 5000, 8000))),
        max_attempts=draw(st.integers(1, 4)),
        retry_delay_ms=draw(st.integers(1, 400)),
        # The buggy agent is only specified for the default first-write transient fault.
        fault_on_attempt=draw(st.integers(1, 3)) if corrected else 1,
        fault_every_attempt=draw(st.booleans()) if corrected else False,
        extra_claim=draw(claim_status_st),
    )


@dataclass
class Summary:
    types: list[str]
    snapshot_ids: list[str]
    per_condition: list[str]
    verdict: str
    alignment: str
    tool_outcomes: list[str]
    claim_statuses: list[str]
    committed_rows: int
    extra: dict = field(default_factory=dict)


def _snapshot_id(identity: str, rows: list[tuple]) -> str:
    """Independent restatement of the documented snapshot digest (checker docstring)."""
    canonical = json.dumps(
        ["hg-snapshot-v1", identity, [list(r) for r in rows]],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _model_corrected(p: Params) -> tuple[list[str], bool]:
    """Independent model of the corrected retry loop -> (attempt outcomes, reports success)."""
    outcomes: list[str] = []
    t = 0
    for attempt in range(1, p.max_attempts + 1):
        if t >= p.window_ms:
            break
        faults = p.fault_every_attempt or attempt == p.fault_on_attempt
        outcomes.append("rolled_back" if faults else "committed")
        if not faults:
            return outcomes, True
        if attempt < p.max_attempts:
            t += p.retry_delay_ms * 2 ** (attempt - 1)
    return outcomes, False


def run_once(p: Params) -> Summary:
    clock = ManualClock(start=T0)
    repo = EvidenceRepository.open_memory(clock=clock)
    expected = p.content if p.equals_mode == "equals_same" else p.content + "-other"
    predicate = (
        Predicate(operator="exists")
        if p.equals_mode == "exists"
        else Predicate(operator="equals", expected=expected)
    )
    cond = ContractCondition(
        observable_source="report",
        predicate=predicate,
        observation_window_ms=p.window_ms,
        required=True,
    )
    contract = OutcomeContract(name="prop-h", version="1", conditions=[cond])
    persist_contract(repo.connection, contract, clock=clock)
    window_start = clock.now()
    xid = repo.insert_execution(
        contract.id, "1", "prop_h", p.implementation, True, start_ts=window_start
    )
    expiry = clock.window_expiry(window_start, p.window_ms)
    db = RunReportDB.create()
    try:
        policy = SeededFaultPolicy(
            seed=p.seed,
            enabled=True,
            fault_on_attempt=p.fault_on_attempt,
            fault_every_attempt=p.fault_every_attempt,
        )
        task = TaskDefinition(
            task_identity="prop_h.persist",
            tool_name=PERSIST_TOOL_NAME,
            payload={"content": p.content},
        )
        tools = build_persistence_tools(
            db=db, repo=repo, execution_id=xid, policy=policy, clock=clock
        )
        agent = (
            BuggyPersistAgent()
            if p.implementation == "buggy"
            else CorrectedPersistAgent(
                db=db,
                clock=clock,
                window_start=window_start,
                window_ms=p.window_ms,
                max_attempts=p.max_attempts,
                retry_delay_ms=p.retry_delay_ms,
            )
        )
        result = agent.run(task, tools)
        claim = record_claim(repo, xid, result, clock)

        checker = make_scenario_checker(
            db=db, repo=repo, clock=clock, condition=cond, contract_version="1"
        )
        first = checker.check(execution_id=xid, window_start=window_start, window_ms=p.window_ms)
        # An unrelated, arbitrary claim must not influence a second read of the same state.
        repo.insert_claim(
            ExecutionClaim(
                execution_id=xid,
                reported_status=p.extra_claim,  # type: ignore[arg-type]
                capture_ts=clock.now(),
                ingestion_seq=0,
                ingestion_ts=clock.now(),
            )
        )
        second = checker.check(execution_id=xid, window_start=window_start, window_ms=p.window_ms)
        observations = [first, second]
        if clock.now() < expiry:
            clock.advance(int((expiry - clock.now()) / timedelta(milliseconds=1)))
            observations.append(
                checker.check(execution_id=xid, window_start=window_start, window_ms=p.window_ms)
            )
        outcome = evaluate_and_persist(repo, clock, xid)

        # Ground truth: a direct read of the committed report DB (separate connection).
        direct = sqlite3.connect(db.path)
        try:
            rows = direct.execute(
                "SELECT id, content, created_at FROM report ORDER BY id"
            ).fetchall()
        finally:
            direct.close()
        matching = len(rows) if p.equals_mode == "exists" else sum(r[1] == expected for r in rows)
        want_snapshot = _snapshot_id(db.report_db_identity, rows)

        stored_obs = repo.list_observations(xid)
        assert [o.id for o in stored_obs] == [o.id for o in observations]
        for o in stored_obs:
            if matching:
                want_type = "positive"
            else:
                want_type = (
                    "authoritative_negative" if o.capture_ts >= expiry else "provisional_negative"
                )
            assert o.observation_type == want_type
            assert o.snapshot_id == want_snapshot  # depends on committed state alone
            assert o.producer_id == "independent_checker"
            assert repo.provenance_verifier().verify(o)
        # Same committed state + same logical time -> identical observation despite the claim.
        assert (first.observation_type, first.snapshot_id, first.condition_binding) == (
            second.observation_type,
            second.snapshot_id,
            second.condition_binding,
        )

        tlis = repo.list_tool_invocations(xid)
        outcomes = [t.outcome for t in tlis]
        assert len(rows) == outcomes.count("committed")  # every committed attempt left a row
        if p.implementation == "buggy":
            assert outcomes == ["rolled_back"] and rows == []
            assert claim.reported_status == "success"
            assert outcome.verdict == "VIOLATION" and outcome.alignment == "OVERCLAIM"
        else:
            assert len(tlis) <= p.max_attempts
            assert all(t.capture_ts < expiry for t in tlis)  # no attempt at/after the deadline
            model_outcomes, model_success = _model_corrected(p)
            assert outcomes == model_outcomes
            assert result.reported_success == model_success
            if result.reported_success:  # never success without the committed row
                assert len(rows) >= 1 and claim.reported_status == "success"
            else:
                assert claim.reported_status == "failure"

        # Verdict: VERIFIED iff a matching committed row existed within the window.
        positives = [o for o in stored_obs if o.observation_type == "positive"]
        assert all(o.capture_ts <= expiry for o in positives)
        if matching:
            assert outcome.verdict == "VERIFIED"
        else:
            assert outcome.verdict == "VIOLATION"  # authoritative negative at/after the deadline
        assert outcome.alignment == alignment_oracle(
            outcome.verdict, [claim.reported_status, p.extra_claim]
        )
        return Summary(
            types=[o.observation_type for o in stored_obs],
            snapshot_ids=[o.snapshot_id for o in stored_obs],
            per_condition=list(outcome.per_condition.values()),
            verdict=outcome.verdict,
            alignment=outcome.alignment,
            tool_outcomes=outcomes,
            claim_statuses=[c.reported_status for c in repo.list_claims(xid)],
            committed_rows=len(rows),
        )
    finally:
        db.teardown()
        assert not db.path.exists()
        repo.close()


# Feature: hauntgraph-core, Property 5: Outcome_Verdict is independent of claim evidence
# Feature: hauntgraph-core, Property 24: Reproducibility — identical seed and configuration
# yield identical results
@prop_settings(40)
@given(p=params_st())
def test_independent_observations_follow_committed_state_not_claims(p):
    leftovers_before = set(reports_root().glob("*")) if reports_root().exists() else set()
    first = run_once(p)
    second = run_once(p)  # determinism: fresh repo + fresh report DB, same configuration
    first.snapshot_ids = second.snapshot_ids = []  # snapshot ids embed the per-run DB identity
    assert first == second
    leftovers_after = set(reports_root().glob("*")) if reports_root().exists() else set()
    assert leftovers_after <= leftovers_before  # every report DB was torn down
