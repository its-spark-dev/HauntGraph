"""``/contracts`` endpoints (Task 12.1)."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import ApiError, not_found
from hauntgraph.api.schemas import OutcomeContractCreate
from hauntgraph.engine.contract_validation import ContractValidationError, persist_contract
from hauntgraph.models.contract import (
    ContractCondition,
    OutcomeContract,
    Predicate,
    new_condition_id,
    new_contract_id,
)

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]

router = APIRouter(tags=["contracts"])


def _build_unvalidated(body: OutcomeContractCreate) -> OutcomeContract:
    """Assemble a contract WITHOUT the model-layer bounds.

    The submission validator in ``engine.contract_validation`` owns the rejection
    messages (R1.4 empty contract, R1.5 non-measurable condition, all-optional), so
    it must see the contract even when the model layer would refuse to build it.
    Ids are minted by the server.
    """
    conditions = [
        ContractCondition.model_construct(
            id=new_condition_id(),
            observable_source=c.observable_source,
            predicate=Predicate(**c.predicate.model_dump()),
            observation_window_ms=c.observation_window_ms,
            required=c.required,
        )
        for c in body.conditions
    ]
    return OutcomeContract.model_construct(
        id=new_contract_id(), name=body.name, version=body.version, conditions=conditions
    )


@router.post("/contracts", response_model=OutcomeContract)
def create_contract(body: OutcomeContractCreate, settings: SettingsDep) -> OutcomeContract:
    if settings.limits.fixture_only:
        raise ApiError(
            403, "fixture_only", "this deployment accepts only the built-in fixture scenario"
        )
    contract = _build_unvalidated(body)
    with open_repo(settings) as repo:
        try:
            # persist_contract validates BEFORE writing: a rejection leaves the store unchanged.
            return persist_contract(repo.connection, contract, clock=None)
        except ContractValidationError as exc:
            extra = {"condition_id": exc.condition_id} if exc.condition_id else {}
            raise ApiError(400, "contract_invalid", exc.message, extra) from exc
        except sqlite3.IntegrityError as exc:
            raise ApiError(
                409,
                "contract_exists",
                f"a contract named {body.name!r} with version {body.version!r} already exists",
            ) from exc


@router.get("/contracts/{contract_id}", response_model=OutcomeContract)
def get_contract(contract_id: str, settings: SettingsDep) -> OutcomeContract:
    with open_repo(settings) as repo:
        found = repo.get_contract(contract_id)
    if found is None:
        raise not_found("contract", contract_id)
    return found


@router.get("/contracts", response_model=list[OutcomeContract])
def list_contracts(settings: SettingsDep, name: str | None = None) -> list[OutcomeContract]:
    with open_repo(settings) as repo:
        return repo.list_contracts(name)
