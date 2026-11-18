"""Run ONE Phantom_Success implementation end to end (Task 12.1).

The vertical slice runs both implementations under one fault configuration. The
REST API needs one implementation at a time, with the fault toggle and seed
chosen by the caller. This module composes the same real parts the slice uses
(``faultlab`` agents, tools, checker, manifest; ``orchestration.evaluation``) and
adds nothing that decides a verdict: the verdict and alignment only arise from
:func:`~hauntgraph.orchestration.evaluation.evaluate_and_persist`.

The isolated report DB is created BEFORE any evidence row is written, so a
failure to create the isolated environment leaves the Evidence_Store unchanged
(:class:`IsolatedEnvironmentUnavailableError`). The report DB is always torn down
once its evidence has been captured.

The slice module is left untouched; this is an additive sibling.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass

from hauntgraph.engine.clock import VirtualClock, clock_backing_of
from hauntgraph.engine.contract_validation import persist_contract, validate_contract_submission
from hauntgraph.faultlab import (
    BuggyPersistAgent,
    CorrectedPersistAgent,
    RunReportDB,
    build_manifest,
    build_persistence_tools,
    make_scenario_checker,
    phantom_task,
    record_claim,
)
from hauntgraph.faultlab.fault import SeededFaultPolicy
from hauntgraph.faultlab.impl_kiro_repair_target import KiroRepairTargetAgent
from hauntgraph.faultlab.phantom_success import DEFAULT_FAULT_SEED, Implementation
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    DEFAULT_WINDOW_MS,
    OBSERVABLE_SOURCE,
    SCENARIO,
)
from hauntgraph.store.repository import EvidenceRepository

IMPLEMENTATION_LABELS: dict[str, str] = {
    "buggy": "buggy-v1",
    "corrected": "corrected-v1",
    "kiro_repair_target": "kiro-repair-target-v1",
}


class IsolatedEnvironmentUnavailableError(RuntimeError):
    """The run-scoped isolated report DB could not be created."""


class ScenarioContractConflictError(RuntimeError):
    """A stored contract holds the scenario's name+version but not its definition."""


@dataclass(frozen=True)
class SingleRunResult:
    """Identifiers of one completed run (all of them are stored rows)."""

    execution_id: str
    report_db_identity: str
    implementation: str
    implementation_version_label: str
    fault_enabled: bool
    seed: int
    contract_id: str
    contract_version: str


def _canonical_condition(window_ms: int) -> ContractCondition:
    return ContractCondition(
        observable_source=OBSERVABLE_SOURCE,
        predicate=Predicate(operator="exists", description="a committed report row exists"),
        observation_window_ms=window_ms,
        required=True,
    )


def _matches_scenario_definition(contract: OutcomeContract, window_ms: int) -> bool:
    if len(contract.conditions) != 1:
        return False
    cond = contract.conditions[0]
    return (
        cond.observable_source == OBSERVABLE_SOURCE
        and cond.predicate.operator == "exists"
        and cond.observation_window_ms == window_ms
        and cond.required
    )


def get_or_create_scenario_contract(
    repo: EvidenceRepository, clock: VirtualClock, window_ms: int = DEFAULT_WINDOW_MS
) -> OutcomeContract:
    """Return the shared scenario contract (name+version), creating it on first use.

    Idempotent and safe under concurrent callers: the ``UNIQUE(name, version)``
    constraint decides the race and the loser re-reads the winner's row.
    Raises :class:`ScenarioContractConflictError` if the stored contract with this
    name and version does not have the scenario's definition (the checker would
    otherwise evaluate some other proposition under the scenario's name).
    """

    def _existing() -> OutcomeContract | None:
        return next(
            (c for c in repo.list_contracts(CONTRACT_NAME) if c.version == CONTRACT_VERSION),
            None,
        )

    found = _existing()
    if found is None:
        contract = OutcomeContract(
            name=CONTRACT_NAME,
            version=CONTRACT_VERSION,
            conditions=[_canonical_condition(window_ms)],
        )
        validate_contract_submission(contract)
        try:
            found = persist_contract(repo.connection, contract, clock=clock)
        except sqlite3.IntegrityError:
            found = _existing()
            if found is None:  # pragma: no cover - the winner's row must be visible
                raise
    if not _matches_scenario_definition(found, window_ms):
        raise ScenarioContractConflictError(
            f"a stored contract named {CONTRACT_NAME!r} version {CONTRACT_VERSION!r} "
            "does not match the scenario definition"
        )
    return found


def run_single_implementation(
    repo: EvidenceRepository,
    clock: VirtualClock,
    contract: OutcomeContract,
    implementation: Implementation,
    *,
    seed: int = DEFAULT_FAULT_SEED,
    fault_enabled: bool = True,
    git_repo_path: str | os.PathLike[str] | None = None,
) -> SingleRunResult:
    """Execute one implementation under ``(seed, fault_enabled)`` and persist everything.

    Creates a NEW execution (fixture) and manifest with a fresh isolated report DB,
    runs the real agent, records the real ToolInvocations and the agent's claim,
    takes real independent checker reads, then evaluates and persists the verdict,
    alignment and findings through ``evaluate_and_persist``.
    """
    try:
        db = RunReportDB.create()
    except (OSError, sqlite3.Error) as exc:
        raise IsolatedEnvironmentUnavailableError(
            f"isolated report database unavailable ({type(exc).__name__})"
        ) from exc
    try:
        condition = contract.conditions[0]
        window_ms = condition.observation_window_ms
        window_start = clock.now()
        execution_id = repo.insert_execution(
            contract.id,
            contract.version,
            SCENARIO,
            IMPLEMENTATION_LABELS[implementation],
            is_fixture=True,
            start_ts=window_start,
            clock_backing=clock_backing_of(clock),
        )
        task = phantom_task()
        policy = SeededFaultPolicy(seed=seed, enabled=fault_enabled, fault_on_attempt=1)
        manifest = repo.insert_manifest(
            build_manifest(
                implementation=implementation,
                execution_id=execution_id,
                contract_id=contract.id,
                contract_version=contract.version,
                task=task,
                policy=policy,
                db=db,
                created_at=clock.now(),
                git_repo_path=git_repo_path,
            )
        )
        tools = build_persistence_tools(
            db=db, repo=repo, execution_id=execution_id, policy=policy, clock=clock
        )
        agent: BuggyPersistAgent | CorrectedPersistAgent | KiroRepairTargetAgent
        if implementation == "buggy":
            agent = BuggyPersistAgent()
        elif implementation == "kiro_repair_target":
            agent = KiroRepairTargetAgent()
        else:
            agent = CorrectedPersistAgent(
                db=db, clock=clock, window_start=window_start, window_ms=window_ms
            )
        # Completion (Task 13.4): the run clock's logical time when the agent's run returns
        # (success or truthful failure), read BEFORE the independent checker and the
        # evaluation. If run() raises there is no completion: end_ts stays NULL.
        agent_result = agent.run(task, tools)
        completed_at = clock.now()
        with repo.write_transaction():  # claim + completion commit together or not at all
            record_claim(repo, execution_id, agent_result, clock)
            repo.complete_execution(execution_id, completed_at)

        checker = make_scenario_checker(
            db=db,
            repo=repo,
            clock=clock,
            condition=condition,
            contract_version=contract.version,
        )
        first = checker.check(
            execution_id=execution_id, window_start=window_start, window_ms=window_ms
        )
        if first.observation_type == "provisional_negative":
            # No committed row yet: advance LOGICAL time past the window (no sleeping)
            # and read again so the negative can become authoritative.
            clock.advance(window_ms)
            checker.check(execution_id=execution_id, window_start=window_start, window_ms=window_ms)
        evaluate_and_persist(repo, clock, execution_id)
    finally:
        db.teardown()
    return SingleRunResult(
        execution_id=execution_id,
        report_db_identity=manifest.report_db_identity,
        implementation=implementation,
        implementation_version_label=IMPLEMENTATION_LABELS[implementation],
        fault_enabled=fault_enabled,
        seed=seed,
        contract_id=contract.id,
        contract_version=contract.version,
    )


__all__ = [
    "IMPLEMENTATION_LABELS",
    "IsolatedEnvironmentUnavailableError",
    "ScenarioContractConflictError",
    "SingleRunResult",
    "get_or_create_scenario_contract",
    "run_single_implementation",
]
