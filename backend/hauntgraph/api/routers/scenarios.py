"""``POST /scenarios/{name}/run`` (Task 12.1).

Runs the REAL pipeline for one implementation: agent, tool invocations, claim,
independent checker, Stage 1, aggregation, alignment, persistence. The caller
chooses only ``impl``, ``fault`` and a bounded ``seed``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import ApiError, not_found
from hauntgraph.api.schemas import ExecutionRef, ScenarioRunRequest
from hauntgraph.engine.clock import ManualClock
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START, SCENARIO
from hauntgraph.orchestration.single_run import (
    IsolatedEnvironmentUnavailableError,
    ScenarioContractConflictError,
    get_or_create_scenario_contract,
    run_single_implementation,
)

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]

router = APIRouter(tags=["scenarios"])


@router.post("/scenarios/{name}/run", response_model=ExecutionRef)
def run_scenario(name: str, body: ScenarioRunRequest, settings: SettingsDep) -> ExecutionRef:
    if name != SCENARIO:
        raise not_found("scenario", name)
    # Deterministic logical clock; each run starts from the same fixed logical instant.
    clock = ManualClock(start=LOGICAL_START)
    with open_repo(settings, clock) as repo:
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
            )
        except IsolatedEnvironmentUnavailableError as exc:
            raise ApiError(409, "isolated_environment_unavailable", str(exc)) from exc
        except ScenarioContractConflictError as exc:
            raise ApiError(409, "scenario_contract_conflict", str(exc)) from exc
    return ExecutionRef(
        execution_id=run.execution_id,
        report_db_identity=run.report_db_identity,
        scenario=SCENARIO,
        impl=run.implementation,
        implementation_version_label=run.implementation_version_label,
        fault=body.fault,
        seed=run.seed,
        is_fixture=True,
        contract_id=run.contract_id,
        contract_version=run.contract_version,
    )
