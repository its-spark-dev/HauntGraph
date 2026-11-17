"""REST API: contract endpoints (Task 12.1). Real FastAPI app, real SQLite store."""

from __future__ import annotations

import pytest

from tests.api_support import assert_no_secrets, make_client, open_repo

GOOD = {
    "name": "orders.persisted",
    "version": "1",
    "conditions": [
        {
            "observable_source": "orders.rows",
            "predicate": {"operator": "exists"},
            "observation_window_ms": 3000,
            "required": True,
        }
    ],
}


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    return make_client(db), db


def _contract_count(db) -> int:
    repo = open_repo(db)
    try:
        return len(repo.list_contracts())
    finally:
        repo.close()


def test_create_get_and_list_contract(env) -> None:
    client, db = env
    resp = client.post("/contracts", json=GOOD)
    assert resp.status_code == 200, resp.text
    created = resp.json()
    assert created["id"].startswith("ctr_") and created["name"] == "orders.persisted"
    assert created["conditions"][0]["id"].startswith("cnd_")
    assert client.get(f"/contracts/{created['id']}").json() == created
    assert client.get("/contracts", params={"name": "orders.persisted"}).json() == [created]
    assert client.get("/contracts", params={"name": "other"}).json() == []
    assert_no_secrets(created, db)


def test_zero_conditions_returns_r1_4_message_and_store_unchanged(env) -> None:
    client, db = env
    for body in ({"name": "x", "conditions": []}, {"name": "x"}):
        resp = client.post("/contracts", json=body)
        assert resp.status_code == 400
        assert resp.json()["error"]["message"] == "at least one Contract_Condition required"
    assert _contract_count(db) == 0


def test_non_measurable_condition_is_named(env) -> None:
    client, db = env
    body = {
        "name": "x",
        "conditions": [
            {"observable_source": "ok.rows", "predicate": {"operator": "exists"}},
            {"observable_source": "t.rows", "predicate": {"operator": "equals"}},
        ],
    }
    resp = client.post("/contracts", json=body)
    assert resp.status_code == 400
    err = resp.json()["error"]
    assert "Contract_Condition #2" in err["message"] and "non-measurable" in err["message"]
    assert err["condition_id"].startswith("cnd_")
    empty_source = {
        "name": "x",
        "conditions": [{"observable_source": "", "predicate": {"operator": "exists"}}],
    }
    resp2 = client.post("/contracts", json=empty_source)
    assert resp2.status_code == 400 and "non-measurable" in resp2.json()["error"]["message"]
    assert _contract_count(db) == 0


def test_all_optional_conditions_rejected(env) -> None:
    client, db = env
    body = {
        "name": "x",
        "conditions": [
            {"observable_source": "a", "predicate": {"operator": "exists"}, "required": False}
        ],
    }
    resp = client.post("/contracts", json=body)
    assert resp.status_code == 400
    assert "all conditions are optional" in resp.json()["error"]["message"]
    assert _contract_count(db) == 0


@pytest.mark.parametrize(
    "body",
    [
        {"conditions": GOOD["conditions"]},  # missing name
        {**GOOD, "unexpected": 1},  # extra field
        {**GOOD, "id": "ctr_client_chosen"},  # ids are server-minted
        {**GOOD, "db_path": "/tmp/x.sqlite3"},  # no path can be supplied
        {
            "name": "x",
            "conditions": [{"observable_source": "a", "predicate": {"operator": "nope"}}],
        },
        {**GOOD, "version": ""},
    ],
)
def test_malformed_body_is_400_with_structured_body(env, body) -> None:
    client, db = env
    resp = client.post("/contracts", json=body)
    assert resp.status_code == 400
    err = resp.json()["error"]
    assert err["code"] == "validation_error" and err["details"]
    assert _contract_count(db) == 0


def test_name_too_long_rejected_by_engine_and_unparseable_json_is_400(env) -> None:
    client, db = env
    assert client.post("/contracts", json={**GOOD, "name": "n" * 129}).status_code == 400
    resp = client.post(
        "/contracts", content=b"{not json", headers={"content-type": "application/json"}
    )
    assert resp.status_code == 400
    assert _contract_count(db) == 0


def test_duplicate_name_and_version_is_409(env) -> None:
    client, _ = env
    assert client.post("/contracts", json=GOOD).status_code == 200
    assert client.post("/contracts", json=GOOD).status_code == 409


def test_get_unknown_contract_is_404(env) -> None:
    client, _ = env
    resp = client.get("/contracts/ctr_missing")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "not_found"


def test_health_still_works_and_cors_is_narrow(env) -> None:
    client, _ = env
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/healthz").json() == {"status": "ok"}
    ok = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_request_models_forbid_extras_and_have_no_privileged_fields() -> None:
    from hauntgraph.api import schemas

    banned = {
        "db_path",
        "path",
        "sql",
        "observation",
        "provenance",
        "is_fixture",
        "verdict",
        "alignment",
    }
    for model in (
        schemas.OutcomeContractCreate,
        schemas.ConditionCreate,
        schemas.PredicateCreate,
        schemas.ScenarioRunRequest,
        schemas.FixRetestRequest,
    ):
        assert model.model_config.get("extra") == "forbid"
        assert not banned & set(model.model_fields)
