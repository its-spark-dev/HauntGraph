"""Task 14.1: the Developer_CLI sample evaluation command, end to end.

Real agents, real isolated report DBs, real checker, real engine, real SQLite files.
Nothing is mocked. Retained evidence DBs go under pytest's tmp_path.
"""

from __future__ import annotations

import inspect
import json
import re
import subprocess
import sys
from importlib.metadata import entry_points
from pathlib import Path

import pytest
from hauntgraph.api.views import current_state
from hauntgraph.cli import evaluate as evaluate_module
from hauntgraph.cli.main import main
from hauntgraph.engine.clock import ManualClock
from hauntgraph.faultlab import reports_root
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.orchestration.single_run import (
    get_or_create_scenario_contract,
    run_single_implementation,
)
from hauntgraph.store.repository import EvidenceRepository

from tests.api_support import make_client, run

BACKEND = Path(__file__).resolve().parents[1]
BUGGY = "phantom_success:buggy"
CORRECTED = "phantom_success:corrected"
ID_RE = re.compile(r"^[a-z]{3}_[0-9A-Z]{26}$")


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "hauntgraph.cli", *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def _json_run(tmp_path: Path, sample: str, *extra: str) -> tuple[dict, Path]:
    db = tmp_path / "evidence.sqlite3"
    proc = _cli("evaluate", "--sample", sample, "--db", str(db), "--format", "json", *extra)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout), db


@pytest.fixture(scope="module")
def buggy(tmp_path_factory):
    return _json_run(tmp_path_factory.mktemp("buggy"), BUGGY)


@pytest.fixture(scope="module")
def corrected(tmp_path_factory):
    return _json_run(tmp_path_factory.mktemp("corrected"), CORRECTED)


def _verdict(doc: dict) -> tuple[str, str]:
    v = doc["verified"]
    return v["outcome_verdict"]["verdict"], v["claim_alignment"]["alignment"]


def test_cli_phantom_success_violation_overclaim(buggy):
    doc, db = buggy
    assert _verdict(doc) == ("VIOLATION", "OVERCLAIM")
    # Reported section: the agent's own, untrusted claim of success and its tool trace.
    reported = doc["reported"]
    assert reported["trust"] == "untrusted_self_report"
    assert [c["reported_status"] for c in reported["claims"]] == ["success"]
    assert all(c["trust"] == "untrusted_self_report" for c in reported["claims"])
    assert [(t["attempt_number"], t["outcome"]) for t in reported["tool_invocations"]] == [
        (1, "rolled_back")
    ]
    # Verified section: independent observations with verified provenance.
    obs = doc["verified"]["observations"]
    assert [o["observation_type"] for o in obs] == [
        "provisional_negative",
        "authoritative_negative",
    ]
    assert all(o["provenance"]["verified"] is True and o["is_fixture"] is True for o in obs)
    assert all(o["provenance"]["snapshot_id"] for o in obs)
    assert doc["fixture"]["is_fixture"] is True
    assert doc["git_proof"]["involved"] is False
    (finding,) = doc["verified"]["findings"]
    assert finding["kind"] == "support" and finding["evidence_ids"]
    # Every identifier is re-fetchable from the retained evidence DB.
    ids = doc["identifiers"]
    assert Path(ids["evidence_db_path"]) == db and db.is_file()
    repo = EvidenceRepository.open(str(db), clock=ManualClock(start=LOGICAL_START))
    try:
        for oid in finding["evidence_ids"] + ids["observation_ids"]:
            assert repo.get_observation(oid) is not None
        for fid in ids["finding_ids"]:
            assert repo.get_finding(fid) is not None
        for cid in ids["claim_ids"]:
            assert repo.get_claim(cid) is not None
        assert repo.get_execution(ids["execution_id"]) is not None
        manifest = repo.get_manifest(ids["execution_id"])
        assert manifest is not None and manifest.id == ids["manifest_id"]
        assert manifest.report_db_identity == ids["report_db_identity"]
    finally:
        repo.close()


def test_cli_corrected_sample_verified_match(corrected):
    doc, _ = corrected
    assert _verdict(doc) == ("VERIFIED", "MATCH")
    assert [o["observation_type"] for o in doc["verified"]["observations"]] == ["positive"]


def test_cli_fault_off_buggy_is_verified(tmp_path):
    doc, _ = _json_run(tmp_path, BUGGY, "--fault", "off")
    assert _verdict(doc) == ("VERIFIED", "MATCH")
    assert doc["sample"]["fault"] == "off"


def test_cli_text_output_sections_and_exit_zero(tmp_path):
    db = tmp_path / "e.sqlite3"
    proc = _cli("evaluate", "--sample", BUGGY, "--db", str(db))
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert (
        out.index("== REPORTED BY THE AGENT")
        < out.index("== INDEPENDENT OUTCOME")
        < out.index("== IDENTIFIERS")
    )
    assert "Outcome_Verdict: VIOLATION" in out and "Claim_Alignment: OVERCLAIM" in out
    assert "UNTRUSTED" in out and "FIXTURE" in out and "No Git proof" in out


def test_cli_text_output_only_real_verdict_word(tmp_path):
    buggy = _cli("evaluate", "--sample", BUGGY, "--db", str(tmp_path / "b.db")).stdout
    assert "VERIFIED" not in buggy and "VIOLATION" in buggy
    fixed = _cli("evaluate", "--sample", CORRECTED, "--db", str(tmp_path / "c.db")).stdout
    assert "VIOLATION" not in fixed and "VERIFIED" in fixed


def test_cli_json_file_and_stdout_dash(tmp_path):
    out = tmp_path / "r.json"
    proc = _cli("evaluate", "--sample", CORRECTED, "--db", str(tmp_path / "a.db"), "--json", "-")
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["schema_version"] == "hauntgraph.cli.evaluate.v1"
    assert "== INDEPENDENT OUTCOME" in proc.stderr
    proc = _cli(
        "evaluate", "--sample", CORRECTED, "--db", str(tmp_path / "b.db"), "--json", str(out)
    )
    assert proc.returncode == 0 and "== INDEPENDENT OUTCOME" in proc.stdout
    assert json.loads(out.read_text())["verified"]["outcome_verdict"]["verdict"] == "VERIFIED"


def test_cli_bad_input_nonzero_exit(tmp_path):
    # Unsupported sample -> 2, names it, no verdict (text and JSON).
    proc = _cli("evaluate", "--sample", "nope:thing", "--db", str(tmp_path / "x.db"))
    assert proc.returncode == 2 and "nope:thing" in proc.stderr
    assert proc.stdout == "" and "VIOLATION" not in proc.stderr
    assert not (tmp_path / "x.db").exists()
    proc = _cli("evaluate", "--sample", "nope:thing", "--format", "json")
    assert proc.returncode == 2 and proc.stdout == ""
    err = json.loads(proc.stderr)["error"]
    assert err["code"] == "unsupported_sample" and "nope:thing" in err["message"]
    # Unknown contract / version -> 3.
    for spec in ("no.such.contract", "phantom_success.report_persisted@99"):
        proc = _cli("evaluate", "--sample", BUGGY, "--contract", spec, "--format", "json")
        assert proc.returncode == 3 and proc.stdout == ""
        err = json.loads(proc.stderr)["error"]
        assert err["code"] == "missing_contract" and spec in err["message"]
    # Known contract by name alone, and with explicit version, is accepted.
    for spec in ("phantom_success.report_persisted", "phantom_success.report_persisted@1"):
        db = tmp_path / f"{len(spec)}.db"
        assert (
            _cli("evaluate", "--sample", BUGGY, "--contract", spec, "--db", str(db)).returncode == 0
        )
    # Existing evidence DB without --overwrite -> 4, file untouched.
    existing = tmp_path / "existing.db"
    existing.write_bytes(b"precious")
    proc = _cli("evaluate", "--sample", BUGGY, "--db", str(existing))
    assert proc.returncode == 4 and proc.stdout == "" and "--overwrite" in proc.stderr
    assert existing.read_bytes() == b"precious"
    # --overwrite replaces it.
    assert _cli("evaluate", "--sample", BUGGY, "--db", str(existing), "--overwrite").returncode == 0
    # Unwritable path -> 4.
    blocker = tmp_path / "file"
    blocker.write_text("x")
    proc = _cli(
        "evaluate", "--sample", BUGGY, "--db", str(blocker / "sub" / "e.db"), "--format", "json"
    )
    assert proc.returncode == 4 and proc.stdout == ""
    assert json.loads(proc.stderr)["error"]["code"] == "environment_unavailable"
    # Unwritable --json target -> 4 and nothing printed to stdout.
    proc = _cli(
        "evaluate",
        "--sample",
        BUGGY,
        "--db",
        str(tmp_path / "j.db"),
        "--json",
        str(blocker / "o.json"),
    )
    assert proc.returncode == 4 and proc.stdout == ""


@pytest.mark.parametrize(
    "flag",
    [
        ["--observation", "x"],
        ["--claim", "success"],
        ["--verdict", "VERIFIED"],
        ["--is-fixture"],
        ["--provenance", "x"],
        ["--classification", "x"],
        ["--seed", "not-a-number"],
        ["--fault", "maybe"],
    ],
)
def test_cli_rejects_flags_that_could_inject_evidence(flag, tmp_path):
    proc = _cli("evaluate", "--sample", BUGGY, "--db", str(tmp_path / "r.db"), *flag)
    assert proc.returncode == 2
    assert proc.stdout == "" and not (tmp_path / "r.db").exists()
    proc = _cli("evaluate", "--sample", BUGGY, "--format", "json", *flag)
    assert proc.returncode == 2 and proc.stdout == ""
    assert json.loads(proc.stderr)["error"]["code"] == "usage_error"


def test_cli_engine_agreement(tmp_path, buggy, corrected):
    for (doc, _db), sample, impl in ((buggy, BUGGY, "buggy"), (corrected, CORRECTED, "corrected")):
        # Direct engine run with the same sample/seed/fault.
        clock = ManualClock(start=LOGICAL_START)
        repo = EvidenceRepository.open(str(tmp_path / f"direct_{impl}.db"), clock=clock)
        try:
            contract = get_or_create_scenario_contract(repo, clock)
            res = run_single_implementation(
                repo, clock, contract, impl, seed=1234, fault_enabled=True  # type: ignore[arg-type]
            )
            verdict, alignment = current_state(repo, res.execution_id)
        finally:
            repo.close()
        assert verdict is not None and alignment is not None
        cli = doc["verified"]
        assert cli["outcome_verdict"]["verdict"] == verdict.verdict
        assert list(cli["outcome_verdict"]["per_condition"].values()) == list(
            verdict.per_condition.values()
        )
        assert cli["claim_alignment"]["alignment"] == alignment.alignment
        # REST API for the same inputs.
        client = make_client(tmp_path / f"api_{impl}.db")
        ref = run(client, impl, fault="on", seed=1234)
        body = client.get(f"/executions/{ref['execution_id']}/verdict").json()
        assert body["current_verdict"]["verdict"] == cli["outcome_verdict"]["verdict"]
        assert body["current_alignment"]["alignment"] == cli["claim_alignment"]["alignment"]
        assert sample in {BUGGY, CORRECTED}


def test_cli_verdict_never_derived_from_claim():
    """Structural guarantee: the CLI module has no path that feeds claims to the engine."""
    src = re.sub(r'""".*?"""', "", inspect.getsource(evaluate_module), flags=re.S)
    for forbidden in ("derive_claim_alignment", "aggregate(", "evaluate_condition", "insert_claim"):
        assert forbidden not in src
    assert "evaluate_and_persist" not in src  # only the existing single-run pipeline decides
    request_fields = set(evaluate_module.EvaluateRequest.__dataclass_fields__)
    assert request_fields == {"sample", "contract", "fault", "seed", "db", "overwrite"}


def test_cli_verified_section_has_no_claim_text(buggy):
    doc, _ = buggy
    claim_ids = set(doc["identifiers"]["claim_ids"])
    claim_details = [json.dumps(c["detail"]) for c in doc["reported"]["claims"]]
    verified = json.dumps(doc["verified"])
    assert not any(cid in verified for cid in claim_ids)
    assert all(d not in verified for d in claim_details if len(d) > 4)
    assert "reported_status" not in verified


def test_cli_json_schema_and_no_secret_leakage(buggy):
    doc, db = buggy
    assert set(doc) == {
        "schema_version",
        "sample",
        "contract",
        "fixture",
        "git_proof",
        "reported",
        "verified",
        "identifiers",
    }
    assert doc["schema_version"] == "hauntgraph.cli.evaluate.v1"
    assert set(doc["verified"]) == {
        "outcome_verdict",
        "claim_alignment",
        "observations",
        "findings",
    }
    assert set(doc["identifiers"]) >= {
        "execution_id",
        "manifest_id",
        "report_db_identity",
        "verdict_record_id",
        "alignment_record_id",
        "observation_ids",
        "finding_ids",
    }
    assert ID_RE.match(doc["identifiers"]["execution_id"].replace("exe_", "exe_"))
    text = json.dumps(doc)
    assert "provenance_mac" not in text and '"mac"' not in text
    repo = EvidenceRepository.open(str(db), clock=ManualClock(start=LOGICAL_START))
    try:
        key_hex = repo._ensure_provenance_key().hex()  # noqa: SLF001 - test-only secret check
    finally:
        repo.close()
    assert key_hex not in text
    assert "/hauntgraph/reports" not in text


def _mask(doc: dict) -> dict:
    v = doc["verified"]
    return {
        "sample": doc["sample"],
        "verdict": v["outcome_verdict"]["verdict"],
        "per_condition": sorted(v["outcome_verdict"]["per_condition"].values()),
        "alignment": v["claim_alignment"]["alignment"],
        "observations": [
            (o["observation_type"], o["is_fixture"], o["provenance"]["verified"])
            for o in v["observations"]
        ],
        "findings": [
            (f["kind"], f["classification"], len(f["evidence_ids"])) for f in v["findings"]
        ],
        "claims": [c["reported_status"] for c in doc["reported"]["claims"]],
        "tools": [t["outcome"] for t in doc["reported"]["tool_invocations"]],
    }


def test_cli_deterministic_across_runs(tmp_path, buggy):
    second, _ = _json_run(tmp_path, BUGGY)
    assert _mask(second) == _mask(buggy[0])
    assert second["identifiers"]["execution_id"] != buggy[0]["identifiers"]["execution_id"]


def test_cli_list_samples_help_and_entry_point():
    proc = _cli("list-samples")
    assert proc.returncode == 0
    assert BUGGY in proc.stdout and CORRECTED in proc.stdout
    assert "phantom_success.report_persisted@1" in proc.stdout
    helped = _cli("--help")
    assert helped.returncode == 0 and "exit codes" in helped.stdout
    helped = _cli("evaluate", "--help")
    assert helped.returncode == 0
    for code in ("0 ", "1 ", "2 ", "3 ", "4 "):
        assert f"\n  {code}" in helped.stdout
    scripts = {ep.name: ep.value for ep in entry_points(group="console_scripts")}
    assert scripts.get("hauntgraph") == "hauntgraph.cli.main:main"


def test_cli_in_process_main_and_default_db_in_temp(capsys):
    assert main(["evaluate", "--sample", CORRECTED, "--format", "json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    path = Path(doc["identifiers"]["evidence_db_path"])
    try:
        assert path.is_file() and not str(path).startswith(str(BACKEND.parent))
    finally:
        path.unlink(missing_ok=True)
    assert main(["evaluate", "--sample", "bogus"]) == 2
    assert capsys.readouterr().out == ""


def test_cli_leaves_no_report_dbs_behind(tmp_path):
    root = reports_root()
    before = {p.name for p in root.glob("*")} if root.exists() else set()
    _json_run(tmp_path, BUGGY)
    after = {p.name for p in root.glob("*")} if root.exists() else set()
    assert after <= before
