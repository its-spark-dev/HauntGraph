"""End-to-end Phantom_Success vertical slice (Task 10.1).

One in-process code path, no network, no LLM, no synthetic verdicts::

    contract -> executions -> REAL agents (buggy, corrected) against isolated
    report DBs -> REAL IndependentChecker observations -> Stage 1 -> aggregation
    -> claim alignment -> persist verdict/alignment/findings -> READ BACK from
    the Evidence_Store -> Before/After comparison.

Everything is built from existing modules (``faultlab.*``, ``engine.*``,
``store.repository``). The two runs share ONE contract, ONE task, ONE fault
configuration and seed. Only the implementation differs. The comparison is of
two already-committed implementations (``fix_case=existing_impls_compared``,
``unverified``), not a development-time fix.

Run it::

    python -m hauntgraph.orchestration.phantom_success_slice [--db PATH]
        [--clock manual|accelerated] [--json PATH|-] [--overwrite]

The evidence DB (a new SQLite file) is RETAINED so results can be inspected. By
default it lives under ``<system temp dir>/hauntgraph/slices/``. The per-run
report DBs are isolated and torn down once their evidence is captured.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    VirtualClock,
    clock_backing_of,
)
from hauntgraph.engine.contract_validation import persist_contract, validate_contract_submission
from hauntgraph.engine.equivalence import check_equivalence
from hauntgraph.engine.git_verify import verify_fix_evidence
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab import (
    BuggyPersistAgent,
    CorrectedPersistAgent,
    RunReportDB,
    build_manifest,
    build_persistence_tools,
    default_fault_policy,
    make_scenario_checker,
    phantom_task,
    record_claim,
    scenario_evidence_is_fixture,
)
from hauntgraph.faultlab.agent import AgentResult
from hauntgraph.faultlab.phantom_success import DEFAULT_FAULT_SEED, Implementation
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.evidence import OutcomeVerdictRecord
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.results import (
    AlignmentSummary,
    ClaimSummary,
    Comparison,
    ContractSummary,
    EquivalenceSummary,
    ExpectationCheck,
    FindingSummary,
    FixEvidenceSummary,
    ManifestSummary,
    ObservationSummary,
    RunSummary,
    SliceResult,
    ToolInvocationSummary,
    VerdictSummary,
    render_json,
    render_summary,
)
from hauntgraph.store.repository import EvidenceRepository

SCENARIO = "phantom_success"
CONTRACT_NAME = "phantom_success.report_persisted"
CONTRACT_VERSION = "1"
OBSERVABLE_SOURCE = "report_db.rows"
DEFAULT_WINDOW_MS = 5000
#: Fixed logical start so manual-clock runs are deterministic.
LOGICAL_START = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
CLOCK_MODES = ("manual", "accelerated")
_ROLES: tuple[tuple[str, Implementation], ...] = (("before", "buggy"), ("after", "corrected"))


def make_clock(mode: str, start: datetime = LOGICAL_START) -> VirtualClock:
    """Build the logical clock for ``mode`` (accelerated uses factor 1.0)."""
    if mode == "manual":
        return ManualClock(start=start)
    if mode == "accelerated":
        return AcceleratedClock(factor=1.0, start=start)
    raise ValueError(f"unknown clock mode {mode!r}; expected one of {CLOCK_MODES}")


def default_db_path() -> Path:
    """A fresh, unique evidence DB path under the system temp dir."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    name = f"phantom_success_{stamp}_{uuid.uuid4().hex[:8]}.sqlite3"
    return Path(tempfile.gettempdir()) / "hauntgraph" / "slices" / name


def _declare_contract(
    repo: EvidenceRepository, clock: VirtualClock, window_ms: int
) -> OutcomeContract:
    condition = ContractCondition(
        observable_source=OBSERVABLE_SOURCE,
        predicate=Predicate(operator="exists", description="a committed report row exists"),
        observation_window_ms=window_ms,
        required=True,
    )
    contract = OutcomeContract(name=CONTRACT_NAME, version=CONTRACT_VERSION, conditions=[condition])
    validate_contract_submission(contract)
    return persist_contract(repo.connection, contract, clock=clock)


def _run_one(
    repo: EvidenceRepository,
    clock: VirtualClock,
    contract: OutcomeContract,
    implementation: Implementation,
    seed: int,
) -> str:
    """Execute one implementation end to end; return its execution id."""
    condition = contract.conditions[0]
    window_ms = condition.observation_window_ms
    window_start = clock.now()
    label = "buggy-v1" if implementation == "buggy" else "corrected-v1"
    execution_id = repo.insert_execution(
        contract.id,
        contract.version,
        SCENARIO,
        label,
        is_fixture=True,
        start_ts=window_start,
        clock_backing=clock_backing_of(clock),
    )
    task = phantom_task()
    policy = default_fault_policy(seed)
    db = RunReportDB.create()
    try:
        repo.insert_manifest(
            build_manifest(
                implementation=implementation,
                execution_id=execution_id,
                contract_id=contract.id,
                contract_version=contract.version,
                task=task,
                policy=policy,
                db=db,
                created_at=clock.now(),
            )
        )
        tools = build_persistence_tools(
            db=db, repo=repo, execution_id=execution_id, policy=policy, clock=clock
        )
        agent: BuggyPersistAgent | CorrectedPersistAgent
        if implementation == "buggy":
            agent = BuggyPersistAgent()
        else:
            agent = CorrectedPersistAgent(
                db=db, clock=clock, window_start=window_start, window_ms=window_ms
            )
        result: AgentResult = agent.run(task, tools)
        completed_at = clock.now()  # genuine completion (Task 13.4), before checker/evaluation
        with repo.write_transaction():
            record_claim(repo, execution_id, result, clock)
            repo.complete_execution(execution_id, completed_at)

        checker = make_scenario_checker(
            db=db,
            repo=repo,
            clock=clock,
            condition=condition,
            contract_version=contract.version,
        )
        # The checker is the only author of Observations.
        checker.check(execution_id=execution_id, window_start=window_start, window_ms=window_ms)
        if implementation == "buggy":
            clock.advance(window_ms)  # logical arithmetic, no sleeping
            checker.check(execution_id=execution_id, window_start=window_start, window_ms=window_ms)
        evaluate_and_persist(repo, clock, execution_id)
    finally:
        db.teardown()  # evidence is captured in the Evidence_Store; report DB is removed
    return execution_id


def read_run_summary(
    repo: EvidenceRepository, execution_id: str, role: str, implementation: str
) -> RunSummary:
    """Build a :class:`RunSummary` purely from rows stored in ``repo``."""
    execution = repo.get_execution(execution_id)
    manifest = repo.get_manifest(execution_id)
    assert execution is not None and execution.start_ts is not None, execution_id
    assert manifest is not None, execution_id
    row = repo.connection.execute(
        "SELECT observation_window_ms FROM contract_condition WHERE contract_id = ? "
        "ORDER BY rowid LIMIT 1",
        (execution.contract_id,),
    ).fetchone()
    history = VerdictHistoryWriter(repo.connection).current(execution_id)
    current = select_current(history.history)
    assert current is not None, f"no verdict persisted for {execution_id}"
    alignments = repo.list_alignments(execution_id)
    assert alignments, f"no alignment persisted for {execution_id}"
    latest_alignment = select_latest_alignment(alignments)
    assert latest_alignment is not None

    def _verdict(v: OutcomeVerdictRecord) -> VerdictSummary:
        return VerdictSummary(
            id=v.id,
            verdict=v.verdict,
            per_condition=dict(v.per_condition),
            evaluation_time=v.evaluation_time,
            seq_cutoff=v.seq_cutoff,
            recorded_at=v.recorded_at,
        )

    return RunSummary(
        role=role,
        implementation=implementation,
        execution_id=execution_id,
        implementation_version_label=manifest.implementation_version_label,
        report_db_identity=manifest.report_db_identity,
        is_fixture=execution.is_fixture,
        evidence_is_fixture=scenario_evidence_is_fixture(repo, execution_id),
        window_start=execution.start_ts,
        window_ms=int(row["observation_window_ms"]),
        manifest=ManifestSummary(
            id=manifest.id,
            task_identity=manifest.task_identity,
            contract_id=manifest.contract_id,
            contract_version=manifest.contract_version,
            logical_input_digest=manifest.logical_input_digest,
            fault_config_digest=manifest.fault_config_digest,
            fault_seed=manifest.fault_seed,
            implementation_version_label=manifest.implementation_version_label,
            source_digest=manifest.source_digest,
            change_reference=manifest.change_reference,
            report_db_identity=manifest.report_db_identity,
        ),
        claims=[
            ClaimSummary(
                id=c.id,
                reported_status=c.reported_status,
                capture_ts=c.capture_ts,
                detail=c.detail,
            )
            for c in repo.list_claims(execution_id)
        ],
        tool_invocations=[
            ToolInvocationSummary(
                id=t.id,
                tool_name=t.tool_name,
                attempt_number=t.attempt_number,
                outcome=t.outcome,
                capture_ts=t.capture_ts,
            )
            for t in repo.list_tool_invocations(execution_id)
        ],
        observations=[
            ObservationSummary(
                id=o.id,
                observation_type=o.observation_type,
                condition_id=o.condition_id,
                capture_ts=o.capture_ts,
                ingestion_seq=o.ingestion_seq,
                snapshot_id=o.snapshot_id,
                source_of_truth_id=o.source_of_truth_id,
                producer_id=o.producer_id,
                is_fixture=o.is_fixture,
                row_count=o.payload.get("row_count"),
            )
            for o in repo.list_observations(execution_id)
        ],
        current_verdict=_verdict(current),
        verdict_history=[_verdict(v) for v in history.history],
        alignment=AlignmentSummary(
            id=latest_alignment.id,
            alignment=latest_alignment.alignment,
            recorded_at=latest_alignment.recorded_at,
        ),
        alignment_history=[
            AlignmentSummary(id=a.id, alignment=a.alignment, recorded_at=a.recorded_at)
            for a in alignments
        ],
        findings=[
            FindingSummary(
                id=f.id,
                kind=f.kind,
                classification=f.classification,
                condition_id=f.condition_id,
                observation_ids=list(f.observation_ids),
                note=f.note,
            )
            for f in repo.list_findings(execution_id)
        ],
    )


def compute_checks(
    before: RunSummary, after: RunSummary, cmp_: Comparison
) -> list[ExpectationCheck]:
    """Expected-outcome checks, computed from the read-back (persisted) evidence."""

    def check(name: str, passed: bool, detail: str) -> ExpectationCheck:
        return ExpectationCheck(name=name, passed=bool(passed), detail=detail)

    def types(run: RunSummary) -> list[str]:
        return [o.observation_type for o in run.observations]

    def outcomes(run: RunSummary) -> list[str]:
        return [t.outcome for t in run.tool_invocations]

    def claim_status(run: RunSummary) -> list[str]:
        return [c.reported_status for c in run.claims]

    return [
        check(
            "buggy verdict is VIOLATION",
            cmp_.before_verdict == "VIOLATION",
            f"got {cmp_.before_verdict}",
        ),
        check(
            "buggy alignment is OVERCLAIM",
            cmp_.before_alignment == "OVERCLAIM",
            f"got {cmp_.before_alignment}",
        ),
        check(
            "corrected verdict is VERIFIED",
            cmp_.after_verdict == "VERIFIED",
            f"got {cmp_.after_verdict}",
        ),
        check(
            "corrected alignment is MATCH",
            cmp_.after_alignment == "MATCH",
            f"got {cmp_.after_alignment}",
        ),
        check(
            "buggy: success claim, rolled_back tool call, authoritative_negative",
            claim_status(before) == ["success"]
            and outcomes(before) == ["rolled_back"]
            and "authoritative_negative" in types(before),
            f"claims={claim_status(before)} tools={outcomes(before)} obs={types(before)}",
        ),
        check(
            "corrected: success claim, rolled_back then committed, positive",
            claim_status(after) == ["success"]
            and outcomes(after) == ["rolled_back", "committed"]
            and "positive" in types(after),
            f"claims={claim_status(after)} tools={outcomes(after)} obs={types(after)}",
        ),
        check(
            "six-field equivalence holds",
            cmp_.equivalence.equivalent,
            f"field_matches={cmp_.equivalence.field_matches}",
        ),
        check(
            "fix evidence is not verified_git",
            cmp_.fix_evidence.status != "verified_git"
            and cmp_.fix_evidence.fix_case == "existing_impls_compared",
            f"{cmp_.fix_evidence.status}/{cmp_.fix_evidence.fix_case}",
        ),
        check(
            "source digests differ",
            cmp_.source_digests_differ,
            "implementation source files differ",
        ),
        check(
            "executions and evidence labeled fixture",
            all(r.is_fixture and r.evidence_is_fixture for r in (before, after))
            and all(o.is_fixture is True for r in (before, after) for o in r.observations),
            "execution.is_fixture and every observation.is_fixture",
        ),
        check(
            "isolated report DBs are distinct",
            before.report_db_identity != after.report_db_identity,
            f"{before.report_db_identity} vs {after.report_db_identity}",
        ),
    ]


def build_result(
    repo: EvidenceRepository,
    contract: OutcomeContract,
    execution_ids: dict[str, str],
    *,
    clock_mode: str,
    db_path: Path,
) -> SliceResult:
    """Read everything back from ``repo`` and assemble the :class:`SliceResult`."""
    runs = {role: read_run_summary(repo, execution_ids[role], role, impl) for role, impl in _ROLES}
    before, after = runs["before"], runs["after"]
    m_before = repo.get_manifest(before.execution_id)
    m_after = repo.get_manifest(after.execution_id)
    assert m_before is not None and m_after is not None
    eq = check_equivalence(m_before, m_after)
    fix = verify_fix_evidence(m_before, m_after)
    comparison = Comparison(
        before_verdict=before.current_verdict.verdict,
        after_verdict=after.current_verdict.verdict,
        before_alignment=before.alignment.alignment,
        after_alignment=after.alignment.alignment,
        equivalence=EquivalenceSummary(
            equivalent=eq.equivalent,
            field_matches=dict(eq.field_matches),
            before_digest=eq.before_digest.digest,
            after_digest=eq.after_digest.digest,
        ),
        fix_evidence=FixEvidenceSummary(
            status=fix.status,
            fix_case=fix.fix_case,
            source_changed=fix.source_changed,
            git_confirmed=fix.git_confirmed,
            change_reference=fix.change_reference,
            reason=fix.reason,
        ),
        source_digests_differ=m_before.source_digest != m_after.source_digest,
    )
    return SliceResult(
        clock_mode=clock_mode,
        evidence_db_path=str(db_path),
        contract=ContractSummary(
            id=contract.id,
            name=contract.name,
            version=contract.version,
            condition_ids=[c.id for c in contract.conditions],
            observation_window_ms=contract.conditions[0].observation_window_ms,
        ),
        before=before,
        after=after,
        comparison=comparison,
        checks=compute_checks(before, after, comparison),
    )


def run_phantom_success_slice(
    db_path: str | Path,
    clock_mode: str = "manual",
    *,
    window_ms: int = DEFAULT_WINDOW_MS,
    seed: int = DEFAULT_FAULT_SEED,
    overwrite: bool = False,
) -> SliceResult:
    """Run the whole slice into a NEW evidence DB at ``db_path``; return the result.

    Raises ``FileExistsError`` if ``db_path`` exists and ``overwrite`` is false.
    The evidence DB is retained afterwards; the report DBs are torn down.
    """
    path = Path(db_path)
    if path.exists():
        if not overwrite:
            raise FileExistsError(f"evidence DB already exists: {path} (use --overwrite)")
        if not path.is_file():
            raise FileExistsError(f"refusing to overwrite a non-file: {path}")
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)

    clock = make_clock(clock_mode)
    repo = EvidenceRepository.open(str(path), clock=clock)
    try:
        contract = _declare_contract(repo, clock, window_ms)
        execution_ids = {role: _run_one(repo, clock, contract, impl, seed) for role, impl in _ROLES}
        return build_result(repo, contract, execution_ids, clock_mode=clock_mode, db_path=path)
    finally:
        repo.close()


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Exit 0 only if every expected outcome holds."""
    parser = argparse.ArgumentParser(
        prog="python -m hauntgraph.orchestration.phantom_success_slice",
        description="Run the Phantom_Success Before/After vertical slice (laboratory fixture).",
    )
    parser.add_argument("--db", help="new evidence DB path (default: unique file in system temp)")
    parser.add_argument("--clock", choices=CLOCK_MODES, default="manual")
    parser.add_argument("--json", dest="json_out", metavar="PATH|-", help="write JSON result")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing --db file")
    args = parser.parse_args(argv)

    db_path = Path(args.db) if args.db else default_db_path()
    if db_path.exists() and not args.overwrite:
        print(f"error: evidence DB already exists: {db_path} (use --overwrite)", file=sys.stderr)
        return 2
    try:
        result = run_phantom_success_slice(db_path, args.clock, overwrite=args.overwrite)
    except (OSError, ValueError, AssertionError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    summary = render_summary(result)
    if args.json_out == "-":
        print(render_json(result))
        print(summary, file=sys.stderr)
    else:
        print(summary)
        if args.json_out:
            Path(args.json_out).write_text(render_json(result) + "\n", encoding="utf-8")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
