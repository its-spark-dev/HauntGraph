"""Task 17.2: server-observed commit identity and source-digest binding (Correction #4)."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.limits import ApiLimits
from hauntgraph.cli.samples import SAMPLES
from hauntgraph.engine.git_verify import head_commit_if_file_matches, verify_fix_evidence
from hauntgraph.faultlab import phantom_success as ps
from hauntgraph.models.evidence import RunManifest

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git binary unavailable")
NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
LABEL = "lbl"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _resolver(label: str) -> str | None:
    return "impl.py" if label == LABEL else None


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def _manifest(digest: str, ref: str | None, label: str = LABEL) -> RunManifest:
    return RunManifest(
        execution_id="exc_x",
        task_identity="t",
        contract_id="ctr_1",
        contract_version="1",
        logical_input_digest="d",
        fault_config_digest="f",
        fault_seed=1,
        implementation_version_label=label,
        source_digest=digest,
        change_reference=ref,
        report_db_identity="run",
        created_at=NOW,
    )


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str, str]:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _git(r, "config", k, v)
    (r / "impl.py").write_text("buggy\n")
    _git(r, "add", "impl.py")
    _git(r, "commit", "-q", "-m", "before")
    before = _git(r, "rev-parse", "HEAD")
    (r / "impl.py").write_text("fixed\n")
    _git(r, "commit", "-q", "-am", "after")
    return r, before, _git(r, "rev-parse", "HEAD")


def _verify(repo_path, b, a, bd, ad, claimed=None):
    return verify_fix_evidence(
        _manifest(bd, b),
        _manifest(ad, a),
        claimed or a,
        repo_path=repo_path,
        source_path_for_label=_resolver,
    )


def test_verified_git_when_digests_bind_to_ancestor_descendant(repo) -> None:
    path, before, after = repo
    result = _verify(path, before, after, _sha("buggy\n"), _sha("fixed\n"))
    assert result.status == "verified_git" and result.git_confirmed


def test_unverified_when_digests_do_not_match_commits(repo) -> None:
    path, before, after = repo
    result = _verify(path, before, after, _sha("buggy\n"), _sha("something else\n"))
    assert result.status == "unverified" and "after source digest does not match" in result.reason
    result = _verify(path, before, after, _sha("nope\n"), _sha("fixed\n"))
    assert result.status == "unverified" and "before source digest does not match" in result.reason


def test_unverified_when_after_is_not_a_descendant(repo) -> None:
    path, before, after = repo
    result = _verify(path, after, before, _sha("fixed\n"), _sha("buggy\n"))
    assert result.status == "unverified"


def test_unverified_when_run_time_tree_was_dirty(repo) -> None:
    """A dirty working tree at run time records change_reference None."""
    path, before, after = repo
    (path / "impl.py").write_text("edited, uncommitted\n")
    ref, reason = head_commit_if_file_matches(path, "impl.py", _sha("edited, uncommitted\n"))
    assert ref is None and "uncommitted" in reason
    result = _verify(path, before, None, _sha("buggy\n"), _sha("edited, uncommitted\n"), after)
    assert result.status == "unverified"
    result = verify_fix_evidence(
        _manifest(_sha("buggy\n"), before),
        _manifest(_sha("edited, uncommitted\n"), None),
        None,
        repo_path=path,
        source_path_for_label=_resolver,
    )
    assert result.status == "unverified"


def test_unverified_when_claimed_ref_is_unrelated(repo, tmp_path: Path) -> None:
    path, before, _after = repo
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _git(other, "config", k, v)
    (other / "impl.py").write_text("fixed\n")
    _git(other, "add", "impl.py")
    _git(other, "commit", "-q", "-m", "unrelated root")
    unrelated = _git(other, "rev-parse", "HEAD")
    result = _verify(path, before, unrelated, _sha("buggy\n"), _sha("fixed\n"))
    assert result.status == "unverified"


def test_unknown_label_or_absent_file_is_unverified(repo) -> None:
    path, before, after = repo
    result = verify_fix_evidence(
        _manifest(_sha("buggy\n"), before, "mystery"),
        _manifest(_sha("fixed\n"), after, "mystery"),
        after,
        repo_path=path,
        source_path_for_label=_resolver,
    )
    assert result.status == "unverified" and "unknown" in result.reason
    result = verify_fix_evidence(
        _manifest(_sha("buggy\n"), before),
        _manifest(_sha("fixed\n"), after),
        after,
        repo_path=path,
        source_path_for_label=lambda _l: "missing.py",
    )
    assert result.status == "unverified" and "absent" in result.reason


def test_observed_change_reference_requires_tracked_identical_file(tmp_path: Path) -> None:
    r = tmp_path / "proj"
    rel = ps.repo_relative_source_path("kiro-repair-target-v1")
    assert rel is not None
    target = r / rel
    target.parent.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _git(r, "config", k, v)
    real = ps.implementation_source_path("kiro_repair_target").read_bytes()
    digest = ps.compute_source_digest("kiro_repair_target")
    target.write_bytes(real)
    # untracked -> None
    assert ps.observe_change_reference("kiro_repair_target", digest, r)[0] is None
    _git(r, "add", rel)
    _git(r, "commit", "-q", "-m", "c")
    head = _git(r, "rev-parse", "HEAD")
    assert ps.observe_change_reference("kiro_repair_target", digest, r)[0] == head
    # committed bytes differ from the digest the run used -> None
    target.write_bytes(real + b"# edit\n")
    _git(r, "commit", "-q", "-am", "edit")
    assert ps.observe_change_reference("kiro_repair_target", digest, r)[0] is None
    assert ps.observe_change_reference("kiro_repair_target", digest, None)[0] is None


def test_kiro_repair_target_is_registered_local_only(tmp_path: Path) -> None:
    assert "phantom_success:kiro_repair_target" in SAMPLES
    assert "kiro_repair_target" not in ps.PUBLIC_IMPLEMENTATIONS
    own = ps.implementation_source_path("kiro_repair_target")
    assert own.name == "impl_kiro_repair_target.py"
    assert (
        ps.compute_source_digest("kiro_repair_target")
        == hashlib.sha256(own.read_bytes()).hexdigest()
    )
    assert ps.compute_source_digest("kiro_repair_target") != ps.compute_source_digest("buggy")
    client = TestClient(create_app(db_path=tmp_path / "e.sqlite3", limits=ApiLimits.unlimited()))
    resp = client.post(
        "/scenarios/phantom_success/run",
        json={"impl": "kiro_repair_target", "fault": "on", "seed": 1234},
    )
    assert resp.status_code == 400
