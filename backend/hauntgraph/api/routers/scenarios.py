"""``POST /scenarios/{name}/run`` (Task 12.1).

Runs the REAL pipeline for one implementation: agent, tool invocations, claim,
independent checker, Stage 1, aggregation, alignment, persistence. The caller
chooses only ``impl``, ``fault`` and a bounded ``seed``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hauntgraph.api.capacity import storage_full
from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import ApiError, not_found
from hauntgraph.api.schemas import ExecutionRef, ScenarioRunRequest, fixture_notice_for
from hauntgraph.engine.clock import ManualClock
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START, SCENARIO
from hauntgraph.orchestration.single_run import (
    IsolatedEnvironmentUnavailableError,
    ScenarioContractConflictError,
    SingleRunResult,
    get_or_create_scenario_contract,
    run_single_implementation,
)

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]

router = APIRouter(tags=["scenarios"])


RETRY_AFTER_SECONDS = "2"


def _execute(
    name: str, body: ScenarioRunRequest, settings: ApiSettings
) -> tuple[SingleRunResult, bool]:
    # Deterministic logical clock; each run starts from the same fixed logical instant.
    clock = ManualClock(start=LOGICAL_START)
    with open_repo(settings, clock) as repo:
        # Evidence is append-only and immutable, so a full store REFUSES new runs;
        # it never evicts old ones.
        retained = int(repo.connection.execute("SELECT COUNT(*) FROM execution").fetchone()[0])
        if storage_full(retained, settings.slots.in_flight - 1, settings.limits.max_retained_runs):
            raise ApiError(
                503, "demo_storage_full", "the demo evidence store is full; no new runs accepted"
            )
        try:
            with settings.contract_lock:
                contract = get_or_create_scenario_contract(repo, clock)
            run = run_single_implementation(
                repo,
                clock,
                contract,
                body.impl,
                seed=body.seed,
                fault_enabled=body.fault == "on",
                git_repo_path=settings.git_repo_path,
            )
            # The label is read back from the stored execution row, never assumed.
            row = repo.get_execution(run.execution_id)
            return run, bool(row is not None and row.is_fixture)
        except IsolatedEnvironmentUnavailableError as exc:
            raise ApiError(409, "isolated_environment_unavailable", str(exc)) from exc
        except ScenarioContractConflictError as exc:
            raise ApiError(409, "scenario_contract_conflict", str(exc)) from exc


@router.post("/scenarios/{name}/run", response_model=ExecutionRef)
def run_scenario(name: str, body: ScenarioRunRequest, settings: SettingsDep) -> ExecutionRef:
    if name != SCENARIO:
        raise not_found("scenario", name)
    settings.maybe_sweep()
    if not settings.slots.try_acquire():
        raise ApiError(
            503,
            "at_capacity",
            "the demo is running its maximum number of scenarios; retry shortly",
            {"retry_after_seconds": int(RETRY_AFTER_SECONDS)},
            {"Retry-After": RETRY_AFTER_SECONDS},
        )
    try:
        settings.hold_run_gate()  # test-only; immediate no-op unless the gate is configured
        run, is_fixture = _execute(name, body, settings)
    finally:
        settings.slots.release()
    return ExecutionRef(
        execution_id=run.execution_id,
        report_db_identity=run.report_db_identity,
        scenario=SCENARIO,
        impl=run.implementation,
        implementation_version_label=run.implementation_version_label,
        fault=body.fault,
        seed=run.seed,
        is_fixture=is_fixture,
        contract_id=run.contract_id,
        contract_version=run.contract_version,
        fixture_notice=fixture_notice_for(is_fixture),
    )
