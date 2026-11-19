"""``/executions/{id}`` read endpoints (Task 12.1 and the read resources the UI needs)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import not_found
from hauntgraph.api.schemas import (
    EvidenceView,
    ExecutionDetail,
    ManifestView,
    VerdictView,
    fixture_notice_for,
)
from hauntgraph.api.views import evidence_view, verdict_view

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]

router = APIRouter(tags=["executions"])


@router.get("/executions/{execution_id}", response_model=ExecutionDetail)
def get_execution(execution_id: str, settings: SettingsDep) -> ExecutionDetail:
    with open_repo(settings) as repo:
        row = repo.get_execution(execution_id)
        if row is None:
            raise not_found("execution", execution_id)
        manifest = repo.get_manifest(execution_id)
    return ExecutionDetail(
        execution_id=row.id,
        contract_id=row.contract_id,
        contract_version=row.contract_version,
        scenario=row.scenario,
        implementation_version_label=row.implementation_version_label,
        is_fixture=row.is_fixture,
        start_ts=row.start_ts,
        end_ts=row.end_ts,
        report_db_identity=manifest.report_db_identity if manifest else None,
        clock_backing=row.clock_backing or "unknown",  # type: ignore[arg-type]
        fixture_notice=fixture_notice_for(row.is_fixture),
    )


@router.get("/executions/{execution_id}/evidence", response_model=EvidenceView)
def get_evidence(execution_id: str, settings: SettingsDep) -> EvidenceView:
    with open_repo(settings) as repo:
        if repo.get_execution(execution_id) is None:
            raise not_found("execution", execution_id)
        return evidence_view(repo, execution_id)


@router.get("/executions/{execution_id}/manifest", response_model=ManifestView)
def get_manifest(execution_id: str, settings: SettingsDep) -> ManifestView:
    with open_repo(settings) as repo:
        row = repo.get_execution(execution_id)
        if row is None:
            raise not_found("execution", execution_id)
        manifest = repo.get_manifest(execution_id)
    if manifest is None:
        raise not_found("manifest for execution", execution_id)
    return ManifestView(
        **manifest.model_dump(),
        is_fixture=row.is_fixture,
        fixture_notice=fixture_notice_for(row.is_fixture),
    )


@router.get("/executions/{execution_id}/verdict", response_model=VerdictView)
def get_verdict(execution_id: str, settings: SettingsDep) -> VerdictView:
    """200 with null ``current_*`` and empty histories if nothing was evaluated yet."""
    with open_repo(settings) as repo:
        if repo.get_execution(execution_id) is None:
            raise not_found("execution", execution_id)
        return verdict_view(repo, execution_id)
