"""``GET /executions/{id}/graph`` and ``/events`` (Task 12.2). Read-only."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import not_found
from hauntgraph.api.schemas import EventsView, GraphView
from hauntgraph.api.views import events_view, graph_view

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]
AsOfSeq = Annotated[
    int | None,
    Query(ge=0, description="Historical view: only records ingested at or before this sequence."),
]

router = APIRouter(tags=["executions"])


@router.get("/executions/{execution_id}/graph", response_model=GraphView)
def get_graph(execution_id: str, settings: SettingsDep, as_of_seq: AsOfSeq = None) -> GraphView:
    with open_repo(settings) as repo:
        if repo.get_execution(execution_id) is None:
            raise not_found("execution", execution_id)
        return graph_view(repo, execution_id, as_of_seq)


@router.get("/executions/{execution_id}/events", response_model=EventsView)
def get_events(execution_id: str, settings: SettingsDep, as_of_seq: AsOfSeq = None) -> EventsView:
    with open_repo(settings) as repo:
        if repo.get_execution(execution_id) is None:
            raise not_found("execution", execution_id)
        return events_view(repo, execution_id, as_of_seq)
