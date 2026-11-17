"""REST API: POST /fix-retest (Task 12.1). Real runs, real manifests, real guards."""

from __future__ import annotations

import pytest

from tests.api_support import assert_no_secrets, make_client, open_repo, run

FIELDS = {
    "task_identity",
    "contract_id",
    "contract_version",
    "logical_input_digest",
    "fault_config_digest",
    "fault_seed",
}


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    client = make_client(db)
    before = run(client, "buggy")["execution_id"]
    after = run(client, "corrected")["execution_id"]
    return client, db, before, after


def _post(client, before, after, **extra):
    return client.post(
        "/fix-retest", json={"before_execution_id": before, "after_execution_id": after, **extra}
    )


def test_buggy_to_corrected_is_200_unverified_existing_impls_compared(env) -> None:
    client, db, before, after = env
    resp = _post(client, before, after)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["equivalence_ok"] is True
    assert body["equivalence"]["equivalent"] is True
    assert set(body["equivalence"]["field_matches"]) == FIELDS
    assert all(body["equivalence"]["field_matches"].values())
    assert {d["field"] for d in body["equivalence"]["field_details"]} == FIELDS
    assert body["fix_evidence_status"] == "unverified"
    assert body["fix_case"] == "existing_impls_compared"
    assert body["source_changed"] is True and body["git_confirmed"] is False
    assert body["proof_requested_but_unverified"] is False
    assert (
        body["before"]["current_verdict"]["verdict"],
        body["after"]["current_verdict"]["verdict"],
    ) == (
        "VIOLATION",
        "VERIFIED",
    )
    assert (
        body["before"]["current_alignment"]["alignment"],
        body["after"]["current_alignment"]["alignment"],
    ) == ("OVERCLAIM", "MATCH")
    assert (
        body["before"]["implementation_version_label"],
        body["after"]["implementation_version_label"],
    ) == (
        "buggy-v1",
        "corrected-v1",
    )
    repo = open_repo(db)
    try:
        assert body["before"]["observation_ids"] == [o.id for o in repo.list_observations(before)]
        assert body["after"]["finding_ids"] == [f.id for f in repo.list_findings(after)]
    finally:
        repo.close()
    assert body["before"]["is_fixture"] is True
    assert_no_secrets(body, db)


def test_prove_fix_without_git_proof_is_200_with_flag(env) -> None:
    client, _, before, after = env
    body = _post(client, before, after, prove_fix=True).json()
    assert body["fix_evidence_status"] == "unverified"
    assert body["proof_requested_but_unverified"] is True
    assert body["fix_case"] == "existing_impls_compared"


def test_client_claimed_commit_cannot_produce_verified_git(env) -> None:
    client, _, before, after = env
    resp = _post(client, before, after, claimed_change_reference="a" * 40, prove_fix=True)
    assert resp.status_code == 200
    body = resp.json()
    assert body["fix_evidence_status"] == "unverified" and body["git_confirmed"] is False
    assert body["claimed_change_reference"] == "a" * 40
    assert body["proof_requested_but_unverified"] is True


def test_same_execution_compared_with_itself_is_reexecution_no_new_fix(env) -> None:
    client, _, before, _ = env
    body = _post(client, before, before).json()
    assert body["equivalence_ok"] is True
    assert body["fix_case"] == "reexecution_no_new_fix"
    assert body["fix_evidence_status"] == "unverified" and body["source_changed"] is False


def test_unknown_execution_is_404(env) -> None:
    client, _, before, _ = env
    ghost = "exe_" + "0" * 26
    for pair in ((before, ghost), (ghost, before)):
        resp = _post(client, *pair)
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "not_found"


def test_execution_without_manifest_is_404(env) -> None:
    client, db, before, _ = env
    repo = open_repo(db)
    try:
        row = repo.get_execution(before)
        assert row is not None and row.start_ts is not None
        bare = repo.insert_execution(
            row.contract_id, "1", "phantom_success", "x", True, row.start_ts
        )
    finally:
        repo.close()
    assert _post(client, before, bare).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"before_execution_id": "x", "after_execution_id": "y"},
        {"before_execution_id": "exe_" + "0" * 26},
        {
            "before_execution_id": "exe_" + "0" * 26,
            "after_execution_id": "exe_" + "0" * 26,
            "extra": 1,
        },
        {
            "before_execution_id": "exe_" + "0" * 26,
            "after_execution_id": "exe_" + "0" * 26,
            "claimed_change_reference": "not-a-sha; rm -rf /",
        },
        {
            "before_execution_id": "exe_" + "0" * 26,
            "after_execution_id": "exe_" + "0" * 26,
            "claimed_change_reference": "abcdef1\n",
        },
        {
            "before_execution_id": "exe_" + "0" * 26,
            "after_execution_id": "exe_" + "0" * 26,
            "prove_fix": "sometimes",
        },
        {
            "before_execution_id": "exe_" + "0" * 26,
            "after_execution_id": "exe_" + "0" * 26,
            "repo_path": "/",
        },
    ],
)
def test_malformed_request_is_400(env, payload) -> None:
    client, *_ = env
    resp = client.post("/fix-retest", json=payload)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "validation_error"


def test_non_equivalent_runs_are_409_with_field_detail(env) -> None:
    client, _, before, _ = env
    other_seed = run(client, "corrected", seed=999)["execution_id"]
    resp = _post(client, before, other_seed)
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "not_equivalent"
    matches = err["equivalence"]["field_matches"]
    assert matches["fault_seed"] is False and matches["task_identity"] is True
    # fault on vs off differs in the fault configuration digest
    fault_off = run(client, "corrected", fault="off")["execution_id"]
    resp2 = _post(client, before, fault_off)
    assert resp2.status_code == 409
    assert resp2.json()["error"]["equivalence"]["field_matches"]["fault_config_digest"] is False


# --- Task 13.3: response matrix, persisted GET, VERIFIED gate, isolation -----------------

ALWAYS = {
    "fix_evidence_status",
    "fix_case",
    "equivalence_ok",
    "proof_requested_but_unverified",
}


def test_plain_comparison_without_git_is_200_unverified(env) -> None:
    client, _, before, after = env
    resp = _post(client, before, after)
    assert resp.status_code == 200
    body = resp.json()
    assert ALWAYS <= set(body)
    assert body["fix_evidence_status"] == "unverified"
    assert body["fix_case"] == "existing_impls_compared"
    assert body["proof_requested_but_unverified"] is False


def test_fixretest_404_400_409_matrix(env) -> None:
    client, _, before, after = env
    ghost = "exe_" + "0" * 26
    assert _post(client, before, ghost).status_code == 404
    assert client.post("/fix-retest", json={"before_execution_id": "x"}).status_code == 400
    odd = run(client, "corrected", seed=7)["execution_id"]
    assert _post(client, before, odd).status_code == 409
    assert _post(client, before, after).status_code == 200
    # GET: unknown well-formed id 404, malformed id 400
    assert client.get("/fix-retest/rtt_" + "0" * 26).status_code == 404
    assert client.get("/fix-retest/nope").status_code == 400
    for resp in (
        _post(client, before, ghost),
        client.get("/fix-retest/rtt_" + "0" * 26),
    ):
        assert set(resp.json()["error"]) >= {"code", "message"}


def test_prove_fix_failed_guard_is_200_flagged(env) -> None:
    client, _, before, after = env
    resp = _post(client, before, after, prove_fix=True)
    assert resp.status_code == 200
    body = resp.json()
    assert body["proof_requested_but_unverified"] is True
    assert body["fix_evidence_status"] == "unverified"
    same = _post(client, before, before, prove_fix=True).json()
    assert same["fix_case"] == "reexecution_no_new_fix"
    assert same["proof_requested_but_unverified"] is True


def test_get_returns_persisted_comparison(env) -> None:
    client, db, before, after = env
    posted = _post(client, before, after, prove_fix=True).json()
    got = client.get(f"/fix-retest/{posted['fix_retest_id']}")
    assert got.status_code == 200
    assert got.json() == posted
    repo = open_repo(db)
    try:
        stored = repo.get_fix_retest(posted["fix_retest_id"])
    finally:
        repo.close()
    assert stored is not None and stored.proof_requested is True
    assert stored.execution_before_id == before and stored.execution_after_id == after
    assert stored.fix_evidence_status == "unverified"


def test_retest_gate_verified_only_with_full_evidence(env) -> None:
    client, db, before, after = env
    body = _post(client, before, after).json()
    assert body["retest_outcome"] == "VERIFIED"
    assert _post(client, after, before).json()["retest_outcome"] == "VIOLATION"
    # an after execution with a manifest but no verdict/observations is INCONCLUSIVE
    repo = open_repo(db)
    try:
        row = repo.get_execution(after)
        manifest = repo.get_manifest(after)
        assert row is not None and manifest is not None and row.start_ts is not None
        bare = repo.insert_execution(
            row.contract_id, row.contract_version, row.scenario, "x", True, row.start_ts
        )
        repo.insert_manifest(
            manifest.model_copy(
                update={"id": "mft_" + "0" * 26, "execution_id": bare, "source_digest": "d" * 64}
            )
        )
    finally:
        repo.close()
    resp = _post(client, before, bare)
    assert resp.status_code == 200, resp.text
    assert resp.json()["retest_outcome"] == "INCONCLUSIVE"
    assert resp.json()["after"]["observation_ids"] == []


def test_retest_reset_state_isolation(env) -> None:
    client, db, before, after = env
    first = _post(client, before, after).json()
    again = _post(client, before, after).json()
    assert first["fix_retest_id"] != again["fix_retest_id"]
    assert first["before"]["report_db_identity"] != first["after"]["report_db_identity"]
    for key in ("before", "after"):
        assert first[key]["observation_ids"] == again[key]["observation_ids"]
    assert not set(first["before"]["observation_ids"]) & set(first["after"]["observation_ids"])
