"""Production guard for HAUNTGRAPH_DEPLOYMENT=public (Task 19.1 readiness).

Each unsafe setting must stop startup with a clear stderr message; a valid public
configuration must start and serve; with the profile unset, behaviour is unchanged.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hauntgraph.api.app import create_app
from hauntgraph.api.config import (
    ENV_CORS_ORIGINS,
    ENV_DEPLOYMENT,
    ENV_EVIDENCE_DB,
    ENV_GIT_REPO,
    ENV_LOCAL_ARTIFACTS,
    ENV_TEST_HOOKS,
    ENV_TEST_RUN_GATE_DIR,
    PublicDeploymentRefused,
)
from hauntgraph.api.limits import ENV_LIMITS, ENV_TRUSTED_PROXIES, ApiLimits

PUBLIC_ENV_NAMES = (
    ENV_CORS_ORIGINS,
    ENV_EVIDENCE_DB,
    ENV_GIT_REPO,
    ENV_LIMITS,
    ENV_LOCAL_ARTIFACTS,
    ENV_TEST_HOOKS,
    ENV_TEST_RUN_GATE_DIR,
    ENV_TRUSTED_PROXIES,
)


@pytest.fixture
def public_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clean, valid public configuration; returns the evidence DB path."""
    for name in PUBLIC_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    db = tmp_path / "data" / "evidence.sqlite3"
    monkeypatch.setenv(ENV_DEPLOYMENT, "public")
    monkeypatch.setenv(ENV_EVIDENCE_DB, str(db))
    return db


def _refused(capsys: pytest.CaptureFixture[str], fragment: str, **kwargs) -> None:
    with pytest.raises(PublicDeploymentRefused, match="REFUSING TO START"):
        create_app(**kwargs)
    err = capsys.readouterr().err
    assert "REFUSING TO START" in err
    assert fragment in err


def test_valid_public_config_starts_and_serves(public_env: Path) -> None:
    app = create_app()
    settings = app.state.settings
    assert settings.deployment == "public"
    assert settings.cors_origins == []  # same-origin only
    assert settings.git_repo_path is None
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    # No cross-origin allowance, in particular not the dev origin.
    resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in resp.headers


def test_valid_public_config_allows_explicit_https_origin(
    public_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_CORS_ORIGINS, "https://demo.example.org")
    assert create_app().state.settings.cors_origins == ["https://demo.example.org"]


def test_refuses_unlimited_limits_env(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    _refused(capsys, "unlimited")


def test_refuses_unlimited_limits_object(
    public_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _refused(capsys, "limits are disabled", limits=ApiLimits.unlimited())


def test_refuses_test_hooks(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(ENV_TEST_HOOKS, "1")
    _refused(capsys, ENV_TEST_HOOKS)


def test_refuses_run_gate_dir(
    public_env: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(ENV_TEST_RUN_GATE_DIR, str(tmp_path))
    _refused(capsys, ENV_TEST_RUN_GATE_DIR)


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "http://localhost:5173",
        "https://localhost",
        "https://127.0.0.1:8443",
        "http://demo.example.org",
        "https://*.example.org",
    ],
)
def test_refuses_bad_cors_origins(
    public_env: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    origin: str,
) -> None:
    monkeypatch.setenv(ENV_CORS_ORIGINS, origin)
    _refused(capsys, ENV_CORS_ORIGINS)


def test_refuses_git_repo_env(
    public_env: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(ENV_GIT_REPO, str(tmp_path))
    _refused(capsys, ENV_GIT_REPO)


def test_refuses_git_repo_argument(
    public_env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _refused(capsys, ENV_GIT_REPO, git_repo_path=tmp_path)


def test_refuses_enabled_local_artifacts(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(ENV_LOCAL_ARTIFACTS, "on")
    _refused(capsys, ENV_LOCAL_ARTIFACTS)


def test_local_artifacts_off_is_accepted(public_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_LOCAL_ARTIFACTS, "off")
    assert create_app().state.settings.deployment == "public"


def test_refuses_missing_evidence_db(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(ENV_EVIDENCE_DB)
    _refused(capsys, ENV_EVIDENCE_DB)


def test_refuses_relative_evidence_db(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(ENV_EVIDENCE_DB, "relative/evidence.sqlite3")
    _refused(capsys, "absolute")


def test_reports_every_problem_at_once(
    public_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(ENV_EVIDENCE_DB)
    monkeypatch.setenv(ENV_TEST_HOOKS, "1")
    monkeypatch.setenv(ENV_CORS_ORIGINS, "*")
    with pytest.raises(PublicDeploymentRefused):
        create_app()
    err = capsys.readouterr().err
    assert ENV_EVIDENCE_DB in err and ENV_TEST_HOOKS in err and ENV_CORS_ORIGINS in err


def test_unknown_deployment_value_fails_fast(
    public_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_DEPLOYMENT, "prod")
    with pytest.raises(ValueError, match=ENV_DEPLOYMENT):
        create_app()


def test_profile_unset_keeps_existing_behaviour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (*PUBLIC_ENV_NAMES, ENV_DEPLOYMENT):
        monkeypatch.delenv(name, raising=False)
    # Unlimited, no explicit DB, dev CORS origin: all still allowed locally.
    monkeypatch.setenv(ENV_LIMITS, "unlimited")
    settings = create_app(limits=ApiLimits.unlimited()).state.settings
    assert settings.deployment == "local"
    assert settings.cors_origins == ["http://localhost:5173"]
    assert settings.db_path is None
