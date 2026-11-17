"""Task 13.2 — Git verification guard (Correction #4)."""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hauntgraph.engine.git_verify import is_valid_sha, verify_fix_evidence
from hauntgraph.models.evidence import RunManifest

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
HAS_GIT = shutil.which("git") is not None
needs_git = pytest.mark.skipif(not HAS_GIT, reason="git binary unavailable")


def _manifest(source_digest: str | None, change_reference: str | None = None) -> RunManifest:
    return RunManifest(
        execution_id="exc_x",
        task_identity="t",
        contract_id="ctr_1",
        contract_version="1",
        logical_input_digest="d",
        fault_config_digest="f",
        fault_seed=1,
        implementation_version_label="impl",
        source_digest=source_digest,
        change_reference=change_reference,
        report_db_identity="run",
        created_at=NOW,
    )


def _run(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return proc.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path):
    r = tmp_path / "repo"
    r.mkdir()
    _run(r, "init", "-q")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _run(r, "config", k, v)
    (r / "impl.py").write_text("print('buggy')\n")
    _run(r, "add", "impl.py")
    _run(r, "commit", "-q", "-m", "before")
    before = _run(r, "rev-parse", "HEAD")
    (r / "impl.py").write_text("print('fixed')\n")
    _run(r, "commit", "-q", "-am", "after")
    after = _run(r, "rev-parse", "HEAD")
    return r, before, after


def test_identical_source_digest_never_verified_git() -> None:
    """Identical digests short-circuit before any Git check, even with a real-looking SHA."""
    b = _manifest("same", "a" * 40)
    a = _manifest("same", "b" * 40)
    result = verify_fix_evidence(b, a, "b" * 40, repo_path="/definitely/not/a/repo")
    assert result.status == "unverified"
    assert result.fix_case == "reexecution_no_new_fix"
    assert result.source_changed is False


@needs_git
def test_identical_digest_with_real_repo_still_unverified(repo) -> None:
    path, before, after = repo
    result = verify_fix_evidence(
        _manifest("same", before), _manifest("same", after), after, repo_path=path
    )
    assert result.status == "unverified" and result.fix_case == "reexecution_no_new_fix"


@needs_git
def test_real_git_before_after_is_verified(repo) -> None:
    path, before, after = repo
    result = verify_fix_evidence(
        _manifest("d1", before), _manifest("d2", after), after, repo_path=path
    )
    assert result.status == "verified_git"
    assert result.fix_case == "verified_development_fix"
    assert result.git_confirmed and result.source_changed
    # Abbreviated SHAs resolve too.
    short = verify_fix_evidence(
        _manifest("d1", before[:10]), _manifest("d2", after[:10]), after[:10], repo_path=path
    )
    assert short.status == "verified_git"


@needs_git
def test_unresolvable_and_reversed_refs_are_unverified(repo) -> None:
    path, before, after = repo
    missing = "deadbeef" * 5
    r1 = verify_fix_evidence(
        _manifest("d1", before), _manifest("d2", missing), missing, repo_path=path
    )
    assert r1.status == "unverified" and r1.fix_case == "existing_impls_compared"
    # Reversed order (after is not a descendant of before) is not a before->after change.
    r2 = verify_fix_evidence(
        _manifest("d1", after), _manifest("d2", before), before, repo_path=path
    )
    assert r2.status == "unverified"
    # Same commit on both sides is no change.
    r3 = verify_fix_evidence(
        _manifest("d1", before), _manifest("d2", before), before, repo_path=path
    )
    assert r3.status == "unverified"


@needs_git
def test_label_and_malformed_refs_rejected_safely(repo, tmp_path: Path) -> None:
    path, before, after = repo
    marker = tmp_path / "pwned"
    evil = [
        "fix-v2",
        "HEAD",
        f"{after}; touch {marker}",
        f"$(touch {marker})",
        "--output=" + str(marker),
        after + "\n",
        "",
    ]
    for ref in evil:
        res = verify_fix_evidence(
            _manifest("d1", before), _manifest("d2", ref or None), ref or None, repo_path=path
        )
        assert res.status == "unverified", ref
    assert not marker.exists()
    assert not is_valid_sha(after + "\n")
    assert is_valid_sha(after) and not is_valid_sha("abc12")


def test_no_repo_or_missing_dir_is_unverified(tmp_path: Path) -> None:
    b, a = _manifest("d1", "a" * 40), _manifest("d2", "b" * 40)
    assert verify_fix_evidence(b, a, "b" * 40).status == "unverified"
    assert verify_fix_evidence(b, a, "b" * 40, repo_path=tmp_path / "nope").status == "unverified"


def test_historical_flag_labels_case_but_never_verifies() -> None:
    res = verify_fix_evidence(_manifest("d1", "a" * 40), _manifest("d2", "b" * 40), historical=True)
    assert res.status == "unverified" and res.fix_case == "recorded_historical"
