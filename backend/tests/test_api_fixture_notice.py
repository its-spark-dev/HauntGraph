"""Fixture label consistency on every evidence-bearing REST response.

ONE rule: ``is_fixture`` is read from the trusted server-side execution row and
``fixture_notice`` is present exactly when that row is a fixture (``None`` otherwise).
Real app, real file-backed store, real fixture runs, and a non-fixture execution created
through the real ``verify-artifact`` path. Nothing is mocked.
"""

from __future__ import annotations

import json

import pytest
from hauntgraph.api.schemas import FIXTURE_NOTICE
from hauntgraph.cli.main import main
from hauntgraph.models.evidence import RunManifest
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START

from tests.api_support import SCENARIO_URL, assert_no_secrets, make_client, open_repo, run

CONTRACT = {
    "name": "notice-report",
    "version": "1",
    "conditions": [
        {"observable_source": "artifact:/status", "predicate": {"operator": "exists"}},
    ],
}

EXECUTION_URLS = ("", "/evidence", "/manifest", "/verdict", "/graph", "/events")


@pytest.fixture
def fixture_env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    client = make_client(db)
    return client, db, run(client, "buggy")


@pytest.fixture
def artifact_env(tmp_path, capsys):
    work = tmp_path / "work"
    work.mkdir()
    (work / "contract.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
    (work / "artifact.json").write_text(json.dumps({"status": "ok"}), encoding="utf-8")
    db = tmp_path / "artifact.sqlite3"
    capsys.readouterr()
    code = main(
        [
            "verify-artifact",
            "--artifact",
            str(work / "artifact.json"),
            "--contract-file",
            str(work / "contract.json"),
            "--allow-root",
            str(work),
            "--db",
            str(db),
            "--format",
            "json",
        ]
    )
    doc = json.loads(capsys.readouterr().out)
    assert code == 0
    return make_client(db), db, doc["identifiers"]["execution_id"]


def test_fixture_run_result_and_reads_carry_row_derived_label(fixture_env) -> None:
    client, db, ref = fixture_env
    xid = ref["execution_id"]
    assert ref["is_fixture"] is True and ref["fixture_notice"] == FIXTURE_NOTICE
    bodies = []
    for suffix in EXECUTION_URLS:
        resp = client.get(f"/executions/{xid}{suffix}")
        assert resp.status_code == 200, suffix
        body = resp.json()
        assert body["fixture_notice"] == FIXTURE_NOTICE, suffix
        bodies.append(body)
    manifest, evidence = bodies[2], bodies[1]
    assert manifest["is_fixture"] is True and evidence["is_fixture"] is True
    assert manifest["execution_id"] == xid and manifest["fault_seed"] == 1234
    bodies.append(ref)
    after = run(client, "corrected")["execution_id"]
    cmp_resp = client.post(
        "/fix-retest", json={"before_execution_id": xid, "after_execution_id": after}
    )
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["fixture_notice"] == FIXTURE_NOTICE
    bodies.append(cmp_resp.json())
    assert_no_secrets(bodies, db)
    assert "provenance_mac" not in json.dumps(bodies)


def test_non_fixture_execution_has_no_fixture_label(artifact_env) -> None:
    client, db, xid = artifact_env
    # The artifact path records no manifest, so the manifest endpoint is a plain 404 ...
    assert client.get(f"/executions/{xid}/manifest").status_code == 404
    # ... until one is stored through the real repository API (then it is labelled non-fixture).
    row = client.get(f"/executions/{xid}").json()
    repo = open_repo(db)
    try:
        repo.insert_manifest(
            RunManifest(
                execution_id=xid,
                task_identity="t",
                contract_id=row["contract_id"],
                contract_version=row["contract_version"],
                logical_input_digest="d",
                fault_config_digest="f",
                fault_seed=0,
                implementation_version_label="local-artifact-v1",
                report_db_identity="r",
                created_at=LOGICAL_START,
            )
        )
    finally:
        repo.close()
    bodies = []
    for suffix in EXECUTION_URLS:
        resp = client.get(f"/executions/{xid}{suffix}")
        assert resp.status_code == 200, suffix
        body = resp.json()
        assert body["fixture_notice"] is None, suffix
        assert "Laboratory fixture" not in resp.text, suffix
        bodies.append(body)
    detail, evidence, manifest = bodies[0], bodies[1], bodies[2]
    assert detail["is_fixture"] is False
    assert evidence["is_fixture"] is False and manifest["is_fixture"] is False
    assert evidence["observations"] and all(
        o["is_fixture"] is False for o in evidence["observations"]
    )
    assert_no_secrets(bodies, db)


def test_label_cannot_be_set_by_the_caller(fixture_env) -> None:
    client, _, ref = fixture_env
    for extra in ({"is_fixture": False}, {"fixture_notice": "x"}, {"is_fixture": True}):
        resp = client.post(SCENARIO_URL, json={"impl": "buggy", **extra})
        assert resp.status_code == 400, extra
    resp = client.post(
        "/fix-retest",
        json={
            "before_execution_id": ref["execution_id"],
            "after_execution_id": ref["execution_id"],
            "is_fixture": False,
        },
    )
    assert resp.status_code == 400
    for suffix in ("", "/evidence", "/manifest"):
        resp = client.get(f"/executions/{ref['execution_id']}{suffix}?is_fixture=false")
        assert resp.json()["fixture_notice"] == FIXTURE_NOTICE
