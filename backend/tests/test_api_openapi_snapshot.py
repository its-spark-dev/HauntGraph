"""The committed OpenAPI snapshot is current and leaks no secret field names (Task 12.2)."""

from __future__ import annotations

import json
from pathlib import Path

from hauntgraph.api.openapi_snapshot import SNAPSHOT_PATH, generate

FORBIDDEN_FIELD_NAMES = {"provenance_mac", "hmac", "key", "db_path", "evidence_db"}
FORBIDDEN_SUBSTRINGS = ("provenance_mac", "hmac", "db_path", "evidence_db")


def _property_names(node: object) -> set[str]:
    names: set[str] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            names |= set(props)
        for value in node.values():
            names |= _property_names(value)
    elif isinstance(node, list):
        for item in node:
            names |= _property_names(item)
    return names


def test_committed_snapshot_equals_generated_schema() -> None:
    assert SNAPSHOT_PATH == Path(__file__).resolve().parents[1] / "openapi.snapshot.json"
    assert SNAPSHOT_PATH.exists(), "openapi snapshot missing; run: make openapi"
    committed = SNAPSHOT_PATH.read_text(encoding="utf-8")
    assert committed == generate(), "backend/openapi.snapshot.json is stale; run: make openapi"
    assert committed.endswith("\n") and not committed.endswith("\n\n")


def test_snapshot_contains_graph_and_events_contract() -> None:
    doc = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert "/executions/{execution_id}/graph" in doc["paths"]
    assert "/executions/{execution_id}/events" in doc["paths"]
    assert {"GraphView", "GraphNode", "GraphEdge", "EventsView", "TimelineEvent"} <= set(
        doc["components"]["schemas"]
    )


def test_schema_components_have_no_forbidden_field_names() -> None:
    components = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))["components"]
    assert not (_property_names(components) & FORBIDDEN_FIELD_NAMES)
    text = json.dumps(components).lower()
    for needle in FORBIDDEN_SUBSTRINGS:
        assert needle not in text, needle
    assert not (set(components["schemas"]) & FORBIDDEN_FIELD_NAMES)


def test_generation_creates_no_database_file() -> None:
    before = set(Path.cwd().rglob("*.sqlite3"))
    generate()
    assert set(Path.cwd().rglob("*.sqlite3")) == before
