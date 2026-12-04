"""Task 14.2: ``verify-artifact`` on a real user JSON artifact, end to end.

Real files in tmp_path, the real pipeline (contract -> execution -> checker ->
Stage 1 -> aggregation -> alignment) and real SQLite evidence DBs. Nothing is mocked.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from hauntgraph.cli.main import main
from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.stage1 import evaluate_condition
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.store.repository import EvidenceRepository

BACKEND = Path(__file__).resolve().parents[1]
SECRET = "SECRET-needle-7f3a9c1d-do-not-store"

CONTRACT = {
    "name": "build-report",
    "version": "1",
    "conditions": [
        {"observable_source": "artifact:json", "predicate": {"operator": "exists"}},
        {"observable_source": "artifact:/status", "predicate": {"operator": "exists"}},
        {
            "observable_source": "artifact:/status",
            "predicate": {"operator": "equals", "expected": "ok"},
        },
        {
            "observable_source": "artifact:/metrics/coverage",
            "predicate": {"operator": "greater_than", "expected": 80},
        },
    ],
}
GOOD = {"status": "ok", "metrics": {"coverage": 91.5}, "token": SECRET}
BAD_VALUE = {"status": "failed", "metrics": {"coverage": 91.5}, "token": SECRET}
MISSING_FIELD = {"metrics": {"coverage": 91.5}, "token": SECRET}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "work"
    root.mkdir()
    (root / "contract.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
    (root / "artifact.json").write_text(json.dumps(GOOD), encoding="utf-8")
    return root


def run(capsys, *args: str, tmp: Path | None = None) -> tuple[int, str, str]:
    capsys.readouterr()
    code = main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def verify(capsys, work: Path, *extra: str, artifact: str = "artifact.json", db: str = "e.db"):
    """Run verify-artifact in JSON mode; returns ``(exit, doc|None, stderr, db_path)``."""
    db_path = work.parent / db
    raw = artifact if (not artifact or "://" in artifact or "\x00" in artifact) else None
    code, out, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        raw if raw is not None else str(work / artifact),
        "--contract-file",
        str(work / "contract.json"),
        "--allow-root",
        str(work),
        "--db",
        str(db_path),
        "--overwrite",
        "--format",
        "json",
        *extra,
    )
    return code, (json.loads(out) if out.strip() else None), err, db_path


def _types(doc: dict) -> list[str]:
    return [o["observation_type"] for o in doc["verified"]["observations"]]


def _verdict(doc: dict) -> tuple[str, str]:
    v = doc["verified"]
    return v["outcome_verdict"]["verdict"], v["claim_alignment"]["alignment"]


# --- genuine artifact --------------------------------------------------------


def test_cli_real_user_json_artifact_verified(capsys, work):
    code, doc, err, db = verify(capsys, work)
    assert code == 0 and err == ""
    assert doc["verified"]["outcome_verdict"]["verdict"] == "VERIFIED"
    obs = doc["verified"]["observations"]
    assert len(obs) == 4 and set(_types(doc)) == {"positive"}
    for o in obs:
        assert o["provenance"]["verified"] is True
        assert o["provenance"]["producer_id"] == "local_artifact_checker"
        assert o["is_fixture"] is False
        assert set(o["payload"]) <= {"present", "note", "source", "checked_at"}
    assert doc["fixture"]["is_fixture"] is False
    assert "laboratory fixture" not in json.dumps(doc).lower()
    assert doc["git_proof"]["involved"] is False
    # Re-readable from the retained DB; the execution row itself is not a fixture.
    repo = EvidenceRepository.open(str(db), clock=ManualClock(start=LOGICAL_START))
    try:
        exe = repo.get_execution(doc["identifiers"]["execution_id"])
        assert exe is not None and exe.is_fixture is False and exe.scenario == "local_artifact"
    finally:
        repo.close()


def test_cli_text_output(capsys, work):
    code, out, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        str(work / "artifact.json"),
        "--contract-file",
        str(work / "contract.json"),
        "--allow-root",
        str(work),
        "--db",
        str(work.parent / "t.db"),
        "--claim",
        "success",
    )
    assert code == 0, err
    assert (
        out.index("== REPORTED BY THE USER")
        < out.index("== INDEPENDENT OUTCOME")
        < out.index("== IDENTIFIERS")
    )
    assert "Outcome_Verdict: VERIFIED" in out and "Claim_Alignment: MATCH" in out
    assert "VIOLATION" not in out and "laboratory fixture" not in out.lower()
    assert "local-artifact checker" in out and "No Git proof" in out
    assert str(work / "artifact.json") not in out  # resolved artifact path never printed


@pytest.mark.parametrize("bad", [BAD_VALUE, MISSING_FIELD])
def test_cli_wrong_or_missing_field_is_violation(capsys, work, bad):
    (work / "artifact.json").write_text(json.dumps(bad), encoding="utf-8")
    code, doc, _, _ = verify(capsys, work)
    assert code == 0
    assert doc["verified"]["outcome_verdict"]["verdict"] == "VIOLATION"
    assert "authoritative_negative" in _types(doc)
    assert all(o["provenance"]["verified"] for o in doc["verified"]["observations"])
    assert any(f["kind"] == "support" for f in doc["verified"]["findings"])


def _only_contract(work: Path, *conds: tuple[str, dict]) -> None:
    contract = {
        "name": "c",
        "version": "1",
        "conditions": [{"observable_source": s, "predicate": p} for s, p in conds],
    }
    (work / "contract.json").write_text(json.dumps(contract), encoding="utf-8")


def _persisted_types(db: Path) -> list[str]:
    conn = sqlite3.connect(db)
    try:
        return [r[0] for r in conn.execute("SELECT observation_type FROM observation")]
    finally:
        conn.close()


UNPARSEABLE = [
    b"{not json",
    b"\xff\xfe\x00bad",
    b"",
    b'{"a": NaN}',
    b'{"a": Infinity}',
    b'{"a": 1, "a": 2}',
    b'{"status": "ok", "status": "ok"}',
]
POINTER_PREDICATES = [
    {"operator": "exists"},
    {"operator": "not_exists"},
    {"operator": "equals", "expected": "ok"},
    {"operator": "not_equals", "expected": "ok"},
    {"operator": "greater_than", "expected": 1},
]


@pytest.mark.parametrize("payload", UNPARSEABLE)
@pytest.mark.parametrize("pred", POINTER_PREDICATES, ids=lambda p: p["operator"])
def test_cli_unparseable_artifact_pointer_is_inconclusive_never_negative(
    capsys, work, payload, pred
):
    """Case 2: an unobservable artifact is never an authoritative negative (incl. not_exists)."""
    _only_contract(work, ("artifact:/status", pred))
    (work / "artifact.json").write_bytes(payload)
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    v = doc["verified"]["outcome_verdict"]
    assert v["verdict"] == "INCONCLUSIVE"
    assert set(v["per_condition"].values()) == {"INCONCLUSIVE"}
    assert _types(doc) == ["checker_error"] == _persisted_types(db)
    assert all(o["provenance"]["snapshot_id"] is None for o in doc["verified"]["observations"])


@pytest.mark.parametrize("payload", UNPARSEABLE)
def test_cli_unparseable_artifact_default_contract_is_inconclusive(capsys, work, payload):
    """Case 2 with pointer-only conditions plus a validity condition: validity is case 3."""
    (work / "artifact.json").write_bytes(payload)
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    v = doc["verified"]["outcome_verdict"]
    # artifact:json is an explicit format-validity condition (case 3): legitimately false.
    assert v["verdict"] == "VIOLATION"
    per = v["per_condition"]
    assert list(per.values()).count("VIOLATION") == 1
    assert list(per.values()).count("INCONCLUSIVE") == 3
    assert sorted(_types(doc)) == ["authoritative_negative"] + ["checker_error"] * 3
    assert sorted(_persisted_types(db)) == sorted(_types(doc))


@pytest.mark.parametrize("payload", UNPARSEABLE)
def test_cli_unparseable_artifact_validity_condition_is_authoritative_negative(
    capsys, work, payload
):
    """Case 3: the contract itself defines format validity, so invalid is a real negative."""
    _only_contract(work, ("artifact:json", {"operator": "exists"}))
    (work / "artifact.json").write_bytes(payload)
    code, doc, _, _ = verify(capsys, work)
    assert code == 0
    assert doc["verified"]["outcome_verdict"]["verdict"] == "VIOLATION"
    assert _types(doc) == ["authoritative_negative"]


@pytest.mark.parametrize(
    ("artifact", "pred", "verdict", "otype"),
    [
        ({"a": 1}, {"operator": "not_exists"}, "VERIFIED", "positive"),  # absent: satisfied
        ({"status": "ok"}, {"operator": "not_exists"}, "VIOLATION", "authoritative_negative"),
        ({"status": "no"}, {"operator": "equals", "expected": "ok"}, "VIOLATION", None),
        ([], {"operator": "exists"}, "VIOLATION", "authoritative_negative"),  # wrong top type
        (7, {"operator": "exists"}, "VIOLATION", "authoritative_negative"),
        ([], {"operator": "not_exists"}, "VERIFIED", "positive"),
        ({}, {"operator": "exists"}, "VIOLATION", "authoritative_negative"),  # unresolved pointer
    ],
)
def test_cli_valid_artifact_false_predicate_is_authoritative(
    capsys, work, artifact, pred, verdict, otype
):
    """Case 1: a valid artifact with a defined predicate gives a legitimate verdict."""
    _only_contract(work, ("artifact:/status", pred))
    (work / "artifact.json").write_text(json.dumps(artifact), encoding="utf-8")
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    assert doc["verified"]["outcome_verdict"]["verdict"] == verdict
    if otype is not None:
        assert _types(doc) == [otype]
    assert "checker_error" not in _persisted_types(db)


def test_cli_valid_json_with_nested_duplicate_free_values_is_still_parsed(capsys, work):
    """Same key in DIFFERENT objects is not a duplicate."""
    _only_contract(work, ("artifact:/a/k", {"operator": "equals", "expected": 1}))
    (work / "artifact.json").write_text('{"a": {"k": 1}, "b": {"k": 2}}', encoding="utf-8")
    code, doc, _, _ = verify(capsys, work)
    assert code == 0 and doc["verified"]["outcome_verdict"]["verdict"] == "VERIFIED"


# --- claims never change the verdict ----------------------------------------


def test_cli_no_claim_not_assessable(capsys, work):
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    assert _verdict(doc) == ("VERIFIED", "NOT_ASSESSABLE")
    assert doc["reported"]["claim_supplied"] is False and doc["reported"]["claims"] == []
    assert doc["identifiers"]["claim_ids"] == []
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM execution_claim").fetchone()[0] == 0
    finally:
        conn.close()
    # Violation without a claim: verdict still computed, alignment still NOT_ASSESSABLE.
    (work / "artifact.json").write_text(json.dumps(BAD_VALUE), encoding="utf-8")
    _, doc2, _, _ = verify(capsys, work)
    assert _verdict(doc2) == ("VIOLATION", "NOT_ASSESSABLE")


@pytest.mark.parametrize(
    ("artifact", "claim", "expected"),
    [
        (BAD_VALUE, "success", ("VIOLATION", "OVERCLAIM")),
        (BAD_VALUE, "failure", ("VIOLATION", "MATCH")),
        (GOOD, "success", ("VERIFIED", "MATCH")),
    ],
)
def test_cli_claim_alignment_matrix(capsys, work, artifact, claim, expected):
    (work / "artifact.json").write_text(json.dumps(artifact), encoding="utf-8")
    code, doc, _, _ = verify(capsys, work, "--claim", claim)
    assert code == 0 and _verdict(doc) == expected
    (claim_row,) = doc["reported"]["claims"]
    assert claim_row["reported_status"] == claim
    assert claim_row["trust"] == "untrusted_user_claim"


@pytest.mark.parametrize("artifact", [GOOD, BAD_VALUE])
def test_cli_claim_never_changes_verdict_or_observations(capsys, work, artifact):
    (work / "artifact.json").write_text(json.dumps(artifact), encoding="utf-8")
    results = []
    for extra in ((), ("--claim", "success"), ("--claim", "failure")):
        _, doc, _, _ = verify(capsys, work, *extra)
        v = doc["verified"]["outcome_verdict"]
        results.append(
            (
                v["verdict"],
                sorted(v["per_condition"].values()),
                _types(doc),
                [o["provenance"]["snapshot_id"] for o in doc["verified"]["observations"]],
            )
        )
    assert results[0] == results[1] == results[2]


def test_cli_deterministic_outcome_across_runs(capsys, work):
    (work / "artifact.json").write_text(json.dumps(BAD_VALUE), encoding="utf-8")
    docs = [verify(capsys, work, "--claim", "success", db=f"d{i}.db")[1] for i in range(2)]

    def shape(doc: dict) -> tuple:
        v = doc["verified"]
        obs = [
            (
                o["observation_type"],
                o["capture_ts"],
                o["provenance"]["snapshot_id"],
                o["provenance"]["source_of_truth_id"],
            )
            for o in v["observations"]
        ]
        return v["outcome_verdict"]["verdict"], v["claim_alignment"]["alignment"], obs

    assert shape(docs[0]) == shape(docs[1])


# --- safety ------------------------------------------------------------------


def _assert_rejected(capsys, work, code, doc, err, db, exit_code=5, reason=None):
    assert code == exit_code
    assert doc is None  # stdout empty: no verdict printed
    payload = json.loads(err)["error"]
    assert payload["exit_code"] == exit_code
    if reason:
        assert payload["reason"] == reason
    assert "VERIFIED" not in err and "VIOLATION" not in err
    assert not db.exists()  # no evidence DB, hence no execution rows


@pytest.fixture
def spy_opens(monkeypatch):
    """Record every path opened through os.open / builtins.open."""
    opened: list[str] = []
    real_os_open, real_open = os.open, open

    def os_open(path, *a, **k):
        opened.append(os.fspath(path))
        return real_os_open(path, *a, **k)

    def builtin_open(file, *a, **k):
        opened.append(os.fspath(file) if not isinstance(file, int) else str(file))
        return real_open(file, *a, **k)

    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr("builtins.open", builtin_open)
    return opened


def test_cli_artifact_safe_rejections(capsys, work, tmp_path, spy_opens):
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    (work / "link_out.json").symlink_to(outside)
    (work / "dir.json").mkdir()
    (work / "big.json").write_bytes(b"x" * 300_000)  # content is not valid JSON on purpose
    cases = {
        "missing": ("nope.json", "missing"),
        "oversized": ("big.json", "oversized"),
        "outside_root": (str(outside), "out_of_scope"),
        "traversal": ("../outside.json", "out_of_scope"),
        "symlink_escape": ("link_out.json", "out_of_scope"),
        "directory": ("dir.json", "not_regular_file"),
        "null_byte": ("artifact.json\x00.json", "invalid_path"),
        "file_url": ("file:///etc/passwd", "invalid_path"),
        "http_url": ("http://example.com/a.json", "invalid_path"),
        "empty": ("", "invalid_path"),
    }
    if hasattr(os, "mkfifo"):
        os.mkfifo(work / "pipe.json")
        cases["fifo"] = ("pipe.json", "not_regular_file")
    for name, (artifact, reason) in cases.items():
        spy_opens.clear()
        code, doc, err, db = verify(capsys, work, artifact=artifact, db=f"rej_{name}.db")
        _assert_rejected(capsys, work, code, doc, err, db, reason=reason)
        # Rejected from stat/realpath alone: the target was never opened.
        for target in ("big.json", "pipe.json", "outside.json", "dir.json", "passwd"):
            assert not any(p.endswith(target) for p in spy_opens), (name, spy_opens)
    # The valid case still works under the same spies (spies are not what blocked it).
    code, doc, _, _ = verify(capsys, work)
    assert code == 0 and doc["verified"]["outcome_verdict"]["verdict"] == "VERIFIED"


def test_cli_rejection_in_text_mode_prints_no_verdict(capsys, work):
    code, out, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        str(work / "missing.json"),
        "--contract-file",
        str(work / "contract.json"),
        "--allow-root",
        str(work),
        "--db",
        str(work.parent / "x.db"),
    )
    assert code == 5 and out == "" and err.startswith("error:")
    assert not (work.parent / "x.db").exists()


def test_cli_artifact_unreadable_is_rejected(capsys, work):
    if os.geteuid() == 0:
        pytest.skip("root can read anything")  # pragma: no cover
    target = work / "secret.json"
    target.write_text("{}", encoding="utf-8")
    target.chmod(0)
    try:
        code, doc, err, db = verify(capsys, work, artifact="secret.json")
    finally:
        target.chmod(0o600)
    _assert_rejected(capsys, work, code, doc, err, db, reason="unreadable")


def test_cli_max_bytes_cannot_exceed_hard_maximum(capsys, work):
    (work / "big.json").write_text('{"pad": "' + "a" * 1_048_576 + '"}', encoding="utf-8")
    code, doc, err, db = verify(capsys, work, "--max-bytes", "99999999", artifact="big.json")
    _assert_rejected(capsys, work, code, doc, err, db, reason="oversized")
    # A tight flag limit also applies (the contract file is small enough to pass).
    (work / "padded.json").write_text(json.dumps({**GOOD, "pad": "p" * 600}), encoding="utf-8")
    code, doc, err, db = verify(capsys, work, "--max-bytes", "500", artifact="padded.json")
    _assert_rejected(capsys, work, code, doc, err, db, reason="oversized")
    code, _, _, _ = verify(capsys, work, "--max-bytes", "0")
    assert code == 2


def test_cli_artifact_growing_after_check_is_rejected(work):
    """TOCTOU: a file that grows after the stat check fails the bounded re-check."""
    from hauntgraph.artifact.scope import InputRejectedError, confine

    f = work / "grow.json"
    f.write_text("{}", encoding="utf-8")
    handle = confine(str(f), str(work.resolve()), 100, "artifact")
    f.write_bytes(b" " * 500)
    with pytest.raises(InputRejectedError) as exc:
        handle.read()
    assert exc.value.reason == "oversized"
    with pytest.raises(InputRejectedError):  # rejection closed the descriptor
        handle.read()
    handle = confine(str(f), str(work.resolve()), 1000, "artifact")
    f.unlink()
    f.write_text("{}", encoding="utf-8")  # recreated at the same path
    with pytest.raises(InputRejectedError):
        handle.read()


def _fresh(work, name="t.json", body="{}", limit=100):
    from hauntgraph.artifact.scope import confine

    f = work / name
    f.write_text(body, encoding="utf-8")
    return f, confine(str(f), str(work.resolve()), limit, "artifact")


def test_confined_unchanged_file_reads_repeatedly_then_close(work):
    from hauntgraph.artifact.scope import InputRejectedError

    _, h = _fresh(work)
    fd = h._holder.fd
    assert h.read() == b"{}" and h.read() == b"{}"  # the checker polls
    h.close()
    with pytest.raises(OSError):
        os.fstat(fd)
    with pytest.raises(InputRejectedError):
        h.read()


def test_confined_fd_closed_on_rejection(work):
    from hauntgraph.artifact.scope import InputRejectedError

    f, h = _fresh(work)
    fd = h._holder.fd
    f.write_bytes(b" " * 500)
    with pytest.raises(InputRejectedError):
        h.read()
    with pytest.raises(OSError):
        os.fstat(fd)


def test_confined_fd_closed_when_never_read(work):
    import gc

    _, h = _fresh(work)
    fd = h._holder.fd
    del h
    gc.collect()
    with pytest.raises(OSError):
        os.fstat(fd)


def test_confined_unlink_after_check_rejected(work):
    from hauntgraph.artifact.scope import InputRejectedError

    f, h = _fresh(work)
    f.unlink()
    with pytest.raises(InputRejectedError):
        h.read()


def test_confined_unlink_recreate_rejected_even_if_same_inode_number(work):
    from hauntgraph.artifact.scope import InputRejectedError

    f, h = _fresh(work)
    f.unlink()
    f.write_text("{}", encoding="utf-8")
    assert os.stat(f).st_ino != h.inode  # held fd keeps the old inode allocated
    with pytest.raises(InputRejectedError):
        h.read()


def test_confined_rename_replace_rejected(work):
    from hauntgraph.artifact.scope import InputRejectedError

    f, h = _fresh(work)
    new = work / "new.json"
    new.write_text("{}", encoding="utf-8")
    os.replace(new, f)
    with pytest.raises(InputRejectedError):
        h.read()


def test_confined_symlink_swapped_onto_path_rejected(work):
    from hauntgraph.artifact.scope import InputRejectedError

    f, h = _fresh(work)
    other = work / "other.json"
    other.write_text("{}", encoding="utf-8")
    f.unlink()
    f.symlink_to(other)
    with pytest.raises(InputRejectedError):
        h.read()


def test_confined_hard_linked_file_reads_ok(work):
    f, _ = _fresh(work)
    os.link(f, work / "alias.json")
    from hauntgraph.artifact.scope import confine

    h = confine(str(f), str(work.resolve()), 100, "artifact")
    assert h.read() == b"{}"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c.update(extra=1),
        lambda c: c["conditions"][0].update(id="cnd_forged"),
        lambda c: c["conditions"][0]["predicate"].update(bogus=1),
        lambda c: c["conditions"].__setitem__(0, {"observable_source": "artifact:/a~2b", **_EX}),
        lambda c: c["conditions"].__setitem__(0, {"observable_source": "artifact:a/b", **_EX}),
        lambda c: c["conditions"].__setitem__(0, {"observable_source": "http://x/y", **_EX}),
        lambda c: c["conditions"].__setitem__(0, {"observable_source": "file:/etc/x", **_EX}),
        lambda c: c["conditions"].__setitem__(
            0,
            {"observable_source": "artifact:/a", "predicate": {"operator": "frobnicate"}},
        ),
        lambda c: c["conditions"].__setitem__(
            0,
            {
                "observable_source": "artifact:json",
                "predicate": {"operator": "equals", "expected": 1},
            },
        ),
        lambda c: c["conditions"].__setitem__(
            0,
            {
                "observable_source": "artifact:/a",
                "predicate": {"operator": "greater_than", "expected": "x"},
            },
        ),
        lambda c: c["conditions"].__setitem__(
            0, {"observable_source": "artifact:/a", "predicate": {"operator": "equals"}}
        ),
        lambda c: c.update(conditions=[]),
        lambda c: [x.update(required=False) for x in c["conditions"]],
        lambda c: c.update(name=""),
    ],
    ids=[
        "unknown_top_key",
        "caller_condition_id",
        "unknown_predicate_key",
        "bad_pointer_escape",
        "pointer_without_slash",
        "url_source",
        "file_source",
        "unsupported_operator",
        "json_source_with_equals",
        "non_numeric_threshold",
        "equals_without_expected",
        "zero_conditions",
        "all_optional",
        "empty_name",
    ],
)
def test_cli_contract_file_errors_exit_3(capsys, work, mutate):
    contract = json.loads(json.dumps(CONTRACT))
    mutate(contract)
    (work / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
    code, doc, err, db = verify(capsys, work)
    _assert_rejected(capsys, work, code, doc, err, db, exit_code=3)


_EX = {"predicate": {"operator": "exists"}}


@pytest.mark.parametrize("content", [b"not json", b"[]", b"\xff", b""])
def test_cli_contract_file_not_a_contract_exit_3(capsys, work, content):
    (work / "contract.json").write_bytes(content)
    code, doc, err, db = verify(capsys, work)
    _assert_rejected(capsys, work, code, doc, err, db, exit_code=3)


def test_cli_contract_file_missing_oversized_or_out_of_scope_exit_3(capsys, work, tmp_path):
    (work / "contract.json").write_text(" " * 300_000 + json.dumps(CONTRACT), encoding="utf-8")
    code, doc, err, db = verify(capsys, work)
    _assert_rejected(capsys, work, code, doc, err, db, exit_code=3, reason="oversized")
    (work / "contract.json").unlink()
    code, doc, err, db = verify(capsys, work)
    _assert_rejected(capsys, work, code, doc, err, db, exit_code=3, reason="missing")
    (tmp_path / "elsewhere.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
    code, _, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        str(work / "artifact.json"),
        "--contract-file",
        str(tmp_path / "elsewhere.json"),
        "--allow-root",
        str(work),
        "--db",
        str(tmp_path / "z.db"),
        "--format",
        "json",
    )
    assert code == 3 and json.loads(err)["error"]["reason"] == "out_of_scope"


def test_cli_db_environment_errors_exit_4(capsys, work):
    db = work.parent / "exists.db"
    db.write_text("x")
    code, out, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        str(work / "artifact.json"),
        "--contract-file",
        str(work / "contract.json"),
        "--allow-root",
        str(work),
        "--db",
        str(db),
    )
    assert code == 4 and out == "" and db.read_text() == "x"


@pytest.mark.parametrize(
    "flag",
    [
        ["--is-fixture", "true"],
        ["--observation-type", "positive"],
        ["--verdict", "VERIFIED"],
        ["--provenance", "x"],
        ["--source-digest", "abc"],
        ["--classification", "Recorded_Fact"],
        ["--claim", "unknown"],
    ],
)
def test_cli_forbidden_flags_rejected(capsys, work, flag):
    code, out, err = run(
        capsys,
        "verify-artifact",
        "--artifact",
        str(work / "artifact.json"),
        "--contract-file",
        str(work / "contract.json"),
        *flag,
    )
    assert code == 2 and out == ""


def test_cli_missing_required_flags_json_usage_error(capsys):
    code, out, err = run(capsys, "verify-artifact", "--format", "json")
    assert code == 2 and out == "" and json.loads(err)["error"]["code"] == "usage_error"


# --- privacy / trust ---------------------------------------------------------


def test_secret_artifact_values_and_paths_never_persisted(capsys, work):
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    blob = b"".join(p.read_bytes() for p in db.parent.glob(db.name + "*"))
    assert SECRET.encode() not in blob
    assert str(work / "artifact.json").encode() not in blob
    assert str(work.resolve() / "artifact.json").encode() not in blob
    # ... and never in the printed result document either.
    rendered = json.dumps(doc)
    assert SECRET not in rendered
    assert str(work / "artifact.json") not in rendered
    assert str(work.resolve() / "artifact.json") not in rendered
    sot = {o["provenance"]["source_of_truth_id"] for o in doc["verified"]["observations"]}
    assert len(sot) == 1 and re.fullmatch(r"artifact:[0-9a-f]{64}", sot.pop())
    # Every text column of every table, not just the raw bytes.
    conn = sqlite3.connect(db)
    try:
        for (table,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall():
            for row in conn.execute(
                f"SELECT * FROM {table}"
            ).fetchall():  # noqa: S608 - fixed names
                assert SECRET not in repr(row)
    finally:
        conn.close()


def test_forged_untagged_artifact_observation_never_changes_verdict(capsys, work):
    (work / "artifact.json").write_text(json.dumps(MISSING_FIELD), encoding="utf-8")
    code, doc, _, db = verify(capsys, work)
    assert code == 0 and doc["verified"]["outcome_verdict"]["verdict"] == "VIOLATION"
    from hauntgraph.models.evidence import Observation
    from hauntgraph.orchestration.evaluation import evaluate_and_persist

    clock = ManualClock(start=LOGICAL_START)
    clock.advance(10_000)
    repo = EvidenceRepository.open(str(db), clock=clock)
    try:
        exe = doc["identifiers"]["execution_id"]
        for cond in doc["contract"]["conditions"]:
            repo.insert_observation(
                Observation(
                    execution_id=exe,
                    condition_id=cond["id"],
                    source="local_artifact_checker",
                    observation_type="positive",
                    capture_ts=clock.now(),
                    ingestion_seq=0,
                    ingestion_ts=clock.now(),
                    classification="Recorded_Fact",
                    producer_id="local_artifact_checker",
                    source_of_truth_id="artifact:" + "0" * 64,
                    snapshot_id="forged",
                    condition_binding="0" * 64,
                    provenance_mac="0" * 64,
                    payload={"present": True},
                )
            )
        clock.advance(1)
        out = evaluate_and_persist(repo, clock, exe)
        assert out.verdict == "VIOLATION"
    finally:
        repo.close()


def test_verdict_equals_direct_engine_computation(capsys, work):
    (work / "artifact.json").write_text(json.dumps(BAD_VALUE), encoding="utf-8")
    code, doc, _, db = verify(capsys, work)
    assert code == 0
    clock = ManualClock(start=LOGICAL_START)
    repo = EvidenceRepository.open(str(db), clock=clock)
    try:
        exe = repo.get_execution(doc["identifiers"]["execution_id"])
        contract = repo.get_contract(exe.contract_id)
        observations = repo.list_observations(exe.id)
        now = max(o.capture_ts for o in observations)
        evals = [
            evaluate_condition(
                c,
                observations,
                now,
                repo.committed_seq_cutoff(),
                clock.window_expiry(exe.start_ts, c.observation_window_ms),
                verifier=repo.provenance_verifier(),
                contract_version=contract.version,
            )
            for c in contract.conditions
        ]
        direct = aggregate(contract.conditions, evals)
    finally:
        repo.close()
    shown = doc["verified"]["outcome_verdict"]
    assert direct.verdict == shown["verdict"] == "VIOLATION"
    assert dict(direct.per_condition) == shown["per_condition"]


# --- capability toggle -------------------------------------------------------

_ID = re.compile(r"\b[a-z]{3}_[0-9A-Z]{26}\b")
_HEX = re.compile(
    r"\b[0-9a-f]{64}\b|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)


def _masked(text: str, tmp_path: Path) -> str:
    text = text.replace(str(tmp_path), "<TMP>")
    return _HEX.sub("<HEX>", _ID.sub("<ID>", text))


def test_cli_capability_toggle_no_effect_on_sample(capsys, work, tmp_path, monkeypatch):
    outputs = {}
    for state in ("on", "off"):
        monkeypatch.setenv("HAUNTGRAPH_LOCAL_ARTIFACTS", state)
        evals = []
        for sample in ("phantom_success:buggy", "phantom_success:corrected"):
            db = tmp_path / state / f"{sample[-6:]}.db"
            code, out, err = run(capsys, "evaluate", "--sample", sample, "--db", str(db))
            assert code == 0, err
            evals.append(_masked(out.replace(str(db), "<DB>"), tmp_path))
        code, listing, _ = run(capsys, "list-samples")
        assert code == 0
        outputs[state] = (evals, listing)
    assert outputs["on"] == outputs["off"]
    # With the toggle off the artifact command is disabled: exit 6, no verdict, no DB.
    code, doc, err, db = verify(capsys, work)
    _assert_rejected(capsys, work, code, doc, err, db, exit_code=6)
    assert json.loads(err)["error"]["code"] == "capability_disabled"
    monkeypatch.setenv("HAUNTGRAPH_LOCAL_ARTIFACTS", "on")
    code, doc, _, _ = verify(capsys, work)
    assert code == 0 and doc["verified"]["outcome_verdict"]["verdict"] == "VERIFIED"


# --- real subprocess (the installed entry point semantics) --------------------


def _cli(*args: str, env_extra: dict | None = None) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **(env_extra or {})}
    return subprocess.run(
        [sys.executable, "-m", "hauntgraph.cli", *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env=env,
    )


def test_subprocess_verified_violation_rejection_and_disabled(work, tmp_path):
    base = [
        "verify-artifact",
        "--contract-file",
        str(work / "contract.json"),
        "--allow-root",
        str(work),
    ]
    ok = _cli(*base, "--artifact", str(work / "artifact.json"), "--db", str(tmp_path / "1.db"))
    assert ok.returncode == 0, ok.stderr
    assert "Outcome_Verdict: VERIFIED" in ok.stdout and "NOT_ASSESSABLE" in ok.stdout
    (work / "bad.json").write_text(json.dumps(BAD_VALUE), encoding="utf-8")
    bad = _cli(
        *base,
        "--artifact",
        str(work / "bad.json"),
        "--claim",
        "success",
        "--db",
        str(tmp_path / "2.db"),
    )
    assert bad.returncode == 0 and "Claim_Alignment: OVERCLAIM" in bad.stdout
    rej = _cli(*base, "--artifact", str(work / "none.json"), "--db", str(tmp_path / "3.db"))
    assert rej.returncode == 5 and rej.stdout == "" and "does not exist" in rej.stderr
    off = _cli(
        *base,
        "--artifact",
        str(work / "artifact.json"),
        "--db",
        str(tmp_path / "4.db"),
        env_extra={"HAUNTGRAPH_LOCAL_ARTIFACTS": "off"},
    )
    assert off.returncode == 6 and off.stdout == ""
    assert not (tmp_path / "3.db").exists() and not (tmp_path / "4.db").exists()


def test_artifact_command_is_not_reachable_through_the_api():
    """The API package must never import the artifact capability, and vice versa."""
    api_dir = BACKEND / "hauntgraph" / "api"
    for py in api_dir.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        assert "hauntgraph.artifact" not in text and "verify-artifact" not in text, py
    from hauntgraph.api.app import create_app  # noqa: PLC0415

    paths = {getattr(r, "path", "") for r in create_app().routes}
    assert not any("artifact" in p for p in paths)
