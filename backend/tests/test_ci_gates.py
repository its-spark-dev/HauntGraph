"""Tests for the CI release gates in ``scripts/ci`` and the workflow files (Task 20.1).

Negative tests build throwaway git repos / source trees in ``tmp_path``. Fake secrets are
assembled from fragments so this file never matches the hygiene secret patterns itself.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_DIR = REPO_ROOT / "scripts" / "ci"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
sys.path.insert(0, str(CI_DIR))

check_hygiene = importlib.import_module("check_hygiene")
no_paid_llm_gate = importlib.import_module("no_paid_llm_gate")
determinism_gate = importlib.import_module("determinism_gate")
demo_smoke = importlib.import_module("demo_smoke")

FAKE_AWS = "AKIA" + "IOSFODNN7EXAMPLE"
FAKE_PRIVATE_KEY = (
    "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIBOgIBAAJB\n-----END RSA PRIVATE KEY-----\n"
)


def _git_repo(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    # `git add` only touches the throwaway repo under tmp_path.
    subprocess.run(["git", "add", "-f", "-A"], cwd=root, check=True)
    return root


def _hygiene(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CI_DIR / "check_hygiene.py"), "--root", str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


# ---- hygiene --------------------------------------------------------------------------


def test_hygiene_passes_on_real_repo() -> None:
    proc = _hygiene(REPO_ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "HYGIENE: PASS" in proc.stdout


@pytest.mark.parametrize(
    ("rel", "content"),
    [
        (".env", "X=1\n"),
        ("data/evidence.sqlite3", "x"),
        ("src/report.db", "x"),
        ("src/config.py", f"KEY = '{FAKE_AWS}'\n"),
        ("keys/server.txt", FAKE_PRIVATE_KEY),
        ("frontend/node_modules/pkg/index.js", "x"),
        ("backend/.venv/pyvenv.cfg", "home = x"),
        ("backend/pkg/__pycache__/m.cpython-311.pyc", "x"),
        ("backend/.hypothesis/constants/abc", "x"),
        ("frontend/dist/app.js", "x"),
    ],
)
def test_hygiene_rejects_bad_tracked_file(tmp_path: Path, rel: str, content: str) -> None:
    root = _git_repo(tmp_path / "r", {"README.md": "ok\n", rel: content})
    proc = _hygiene(root)
    assert proc.returncode != 0
    assert rel in proc.stdout
    assert "HYGIENE: FAIL" in proc.stdout


def test_hygiene_reports_line_numbers_and_other_secret_shapes(tmp_path: Path) -> None:
    text = "a\nb\n" + "tok = 'Bearer " + "abcdefghijklmnopqrstuvwxyz0123'\n"
    text += "gh = '" + "ghp_" + "a" * 36 + "'\nsk = '" + "sk-" + "A" * 24 + "'\n"
    root = _git_repo(tmp_path / "r", {"x.py": text})
    out = _hygiene(root).stdout
    assert "x.py:3: [bearer-token]" in out
    assert "x.py:4: [github-token]" in out
    assert "x.py:5: [api-key-sk]" in out


def test_hygiene_allows_env_example_and_harmless_text(tmp_path: Path) -> None:
    root = _git_repo(
        tmp_path / "r",
        {".env.example": "X=\n", "a.md": "risk-assessment-of-something-quite-long\n"},
    )
    assert _hygiene(root).returncode == 0


def test_hygiene_flags_large_file(tmp_path: Path) -> None:
    root = _git_repo(tmp_path / "r", {"big.txt": "x" * 2000})
    violations = check_hygiene.check(root, max_bytes=1000)
    assert [v[2] for v in violations] == ["large-file"]


def test_hygiene_allowlist_matches_only_exact_path(tmp_path: Path) -> None:
    secret = f"KEY = '{FAKE_AWS}'\n"
    root = _git_repo(tmp_path / "r", {"tests/ok.py": secret, "tests/other.py": secret})
    violations = check_hygiene.check(root, allowlist={"tests/ok.py": "fake"})
    assert {v[0] for v in violations} == {"tests/other.py"}


def test_real_allowlist_is_minimal() -> None:
    assert set(check_hygiene.CONTENT_ALLOWLIST) == {"backend/tests/test_redaction.py"}


# ---- no-paid-LLM gate ----------------------------------------------------------------


def _static(root: Path) -> list[tuple[str, str]]:
    return no_paid_llm_gate.scan_static(root)


def _gate_cli(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(CI_DIR / "no_paid_llm_gate.py"),
            "--root",
            str(root),
            "--skip-runtime",
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_no_paid_llm_static_scan_passes_on_real_repo() -> None:
    assert _static(REPO_ROOT) == []


@pytest.mark.parametrize(
    ("rel", "content", "needle"),
    [
        ("backend/hauntgraph/a.py", "import openai\n", "openai"),
        ("backend/hauntgraph/a.py", "from anthropic import Anthropic\n", "anthropic"),
        ("backend/hauntgraph/a.py", "from langchain_core import x\n", "langchain_core"),
        ("backend/hauntgraph/a.py", "import google.generativeai as g\n", "google.generativeai"),
        ("backend/hauntgraph/a.py", "URL = 'https://api." + "openai.com/v1'\n", "api.openai.com"),
        (
            "backend/pyproject.toml",
            '[project]\nname="x"\ndependencies=["anthropic>=0.3"]\n',
            "anthropic",
        ),
        (
            "backend/pyproject.toml",
            '[project]\nname="x"\n[project.optional-dependencies]\ndev=["LangChain-Core"]\n',
            "LangChain-Core",
        ),
        ("frontend/package.json", '{"dependencies": {"openai": "^4"}}', "openai"),
        (
            "frontend/package-lock.json",
            '{"packages": {"": {}, "node_modules/@anthropic-ai/sdk": {}}}',
            "@anthropic-ai/sdk",
        ),
    ],
)
def test_no_paid_llm_static_scan_rejects(
    tmp_path: Path, rel: str, content: str, needle: str
) -> None:
    (tmp_path / "backend" / "hauntgraph").mkdir(parents=True)
    target = tmp_path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    findings = _static(tmp_path)
    assert findings and any(needle in msg for _, msg in findings), findings
    proc = _gate_cli(tmp_path)
    assert proc.returncode != 0
    assert "NO-PAID-LLM: FAIL" in proc.stdout


def test_no_paid_llm_static_scan_accepts_benign_tree(tmp_path: Path) -> None:
    pkg = tmp_path / "backend" / "hauntgraph"
    pkg.mkdir(parents=True)
    (pkg / "a.py").write_text("import json\nfrom pydantic import BaseModel\n", encoding="utf-8")
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text('{"dependencies": {"react": "1"}}')
    assert _static(tmp_path) == []
    assert _gate_cli(tmp_path).returncode == 0


def test_offline_runner_blocks_and_records_network_attempts(tmp_path: Path) -> None:
    log = tmp_path / "net.jsonl"
    code = (
        "import socket\n"
        "for fn in (lambda: socket.create_connection(('203.0.113.1', 80)),\n"
        "           lambda: socket.getaddrinfo('example.invalid', 80),\n"
        "           lambda: socket.socket().connect(('203.0.113.1', 80))):\n"
        "    try:\n"
        "        fn()\n"
        "    except OSError:\n"
        "        pass\n"
        "    else:\n"
        "        raise SystemExit(7)\n"
        "raise SystemExit(0)\n"
    )
    proc = subprocess.run(
        [sys.executable, str(CI_DIR / "offline_run.py"), "--log", str(log), "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    apis = [line for line in log.read_text().splitlines() if line]
    assert len(apis) == 3
    assert "socket.create_connection" in apis[0] and "socket.getaddrinfo" in apis[1]
    assert "socket.socket.connect" in apis[2]


def test_offline_runner_propagates_exit_code_and_clean_log(tmp_path: Path) -> None:
    log = tmp_path / "net.jsonl"
    proc = subprocess.run(
        [
            sys.executable,
            str(CI_DIR / "offline_run.py"),
            "--log",
            str(log),
            "-c",
            "raise SystemExit(3)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 3
    assert log.read_text() == ""


def test_clean_env_strips_credentials_and_hauntgraph_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    common = importlib.import_module("_common")
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HAUNTGRAPH_ANYTHING", "MY_SECRET"):
        monkeypatch.setenv(name, "x")
    env = common.clean_env()
    assert not {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HAUNTGRAPH_ANYTHING", "MY_SECRET"} & set(
        env
    )
    assert "PATH" in env


# ---- determinism gate ----------------------------------------------------------------


def _result(
    verdict: str = "VIOLATION", ulid: str = "0" * 26, ts: str = "2025-01-01T12:00:00Z"
) -> dict:
    snap = ("a" if ulid.startswith("0") else "b") * 64
    return {
        "clock_mode": "manual",
        "evidence_db_path": f"/tmp/{ulid}.sqlite3",
        "contract": {"id": f"ctr_{ulid}", "condition_ids": [f"cnd_{ulid}"]},
        "before": {
            "observations": [
                {"id": f"obs_{ulid}", "snapshot_id": snap, "capture_ts": ts},
                {"id": f"obs_{ulid[:-1]}Z", "snapshot_id": snap, "capture_ts": ts},
            ],
            "current_verdict": {"verdict": verdict, "per_condition": {f"cnd_{ulid}": "VIOLATION"}},
        },
        "comparison": {"equivalence": {"before_digest": snap, "after_digest": snap}},
    }


def test_determinism_ignores_run_unique_values() -> None:
    a, b = _result(ulid="0" * 26), _result(ulid="1" * 26)
    assert determinism_gate.compare_runs(a, b, "manual") == []


def test_determinism_detects_differing_verdict() -> None:
    diffs = determinism_gate.compare_runs(_result("VIOLATION"), _result("VERIFIED"), "manual")
    assert any("verdict" in d for d in diffs)


def test_determinism_compares_timestamps_in_manual_but_not_accelerated() -> None:
    a, b = _result(ts="2025-01-01T12:00:00Z"), _result(ts="2025-01-01T12:00:01Z")
    assert determinism_gate.compare_runs(a, b, "manual")
    assert determinism_gate.compare_runs(a, b, "accelerated") == []


def test_determinism_still_enforces_cross_reference_structure() -> None:
    a, b = _result(), _result()
    b["before"]["observations"][1]["snapshot_id"] = "c" * 64  # split a shared snapshot
    assert determinism_gate.compare_runs(a, b, "manual")


def test_determinism_check_all_with_fake_runner() -> None:
    equal = determinism_gate.check_all(lambda clock, i: _result(ulid=str(i) * 26))
    assert equal == {"manual": [], "accelerated": []}
    flaky = determinism_gate.check_all(
        lambda clock, i: _result("VIOLATION" if i == 1 else "VERIFIED")
    )
    assert all(flaky.values())


# ---- demo smoke expectations ---------------------------------------------------------


def _slice() -> dict:
    return {
        "comparison": {
            "before_verdict": "VIOLATION",
            "before_alignment": "OVERCLAIM",
            "after_verdict": "VERIFIED",
            "after_alignment": "MATCH",
            "equivalence": {"equivalent": True},
            "fix_evidence": {"status": "unverified"},
        },
        "checks": [{"passed": True}],
    }


def test_demo_smoke_expectations() -> None:
    assert demo_smoke.expectation_failures(_slice()) == []
    bad = _slice()
    bad["comparison"]["fix_evidence"]["status"] = "verified_git"
    bad["checks"].append({"passed": False})
    assert len(demo_smoke.expectation_failures(bad)) == 2


# ---- Hypothesis exploration switch ---------------------------------------------------


def test_prop_settings_default_is_derandomized(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.hypothesis_strategies import prop_settings

    monkeypatch.delenv("HAUNTGRAPH_PBT_EXPLORE", raising=False)
    monkeypatch.setenv("HAUNTGRAPH_PBT_EXAMPLES", "7")  # ignored outside exploration mode
    s = prop_settings(40)
    assert s.derandomize is True and s.max_examples == 40 and s.deadline is None


def test_prop_settings_explore_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.hypothesis_strategies import prop_settings

    monkeypatch.setenv("HAUNTGRAPH_PBT_EXPLORE", "1")
    monkeypatch.delenv("HAUNTGRAPH_PBT_EXAMPLES", raising=False)
    assert prop_settings(40).derandomize is False and prop_settings(40).max_examples == 40
    monkeypatch.setenv("HAUNTGRAPH_PBT_EXAMPLES", "500")
    assert prop_settings(40).max_examples == 500
    monkeypatch.setenv("HAUNTGRAPH_PBT_EXPLORE", "")  # empty (as in ci.yml) => default
    assert prop_settings(40).derandomize is True


# ---- workflow files ------------------------------------------------------------------

_TOP_KEY = re.compile(r'^("on"|on|[A-Za-z_][\w-]*):', re.MULTILINE)


def _text(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def _top_keys(text: str) -> set[str]:
    return {m.group(1).strip('"') for m in _TOP_KEY.finditer(text)}


@pytest.mark.parametrize("name", ["ci.yml", "pbt-exploration.yml"])
def test_workflow_structure(name: str) -> None:
    text = _text(name)
    # Stdlib structural checks (always run; no YAML parser required).
    assert {"name", "on", "jobs", "permissions"} <= _top_keys(text)
    assert re.search(r"^permissions:\n  contents: read\n(?!  \w)", text, re.MULTILINE)
    assert "secrets." not in text
    assert "pull_request_target" not in text
    assert "\t" not in text
    assert text.count("runs-on: ubuntu-latest") == len(re.findall(r"^\s+runs-on:", text, re.M))
    # Full parse when a parser is importable.
    try:
        import yaml
    except ImportError:
        return
    doc = yaml.safe_load(text)
    triggers = doc.get("on", doc.get(True))  # YAML 1.1 reads bare `on` as True
    assert doc["name"] and doc["jobs"]
    assert doc["permissions"] == {"contents": "read"}
    assert all(
        "permissions" not in j or j["permissions"] == {"contents": "read"}
        for j in doc["jobs"].values()
    )
    if name == "pbt-exploration.yml":
        assert set(triggers) == {"workflow_dispatch"}
        assert "examples" in triggers["workflow_dispatch"]["inputs"]
    else:
        assert {"push", "pull_request"} <= set(triggers)
        assert {
            "backend",
            "frontend",
            "clean_clone_repro_gate",
            "three_minute_arc_gate",
        } <= set(doc["jobs"])


def test_ordinary_ci_is_derandomized_and_exploration_is_opt_in() -> None:
    ci = _text("ci.yml")
    # Never set to a non-empty value in ordinary CI.
    for m in re.finditer(r"HAUNTGRAPH_PBT_(EXPLORE|EXAMPLES)\s*:\s*(.*)", ci):
        assert m.group(2).strip() in ('""', "''"), m.group(0)
    assert "--hypothesis-seed=0" in ci
    exploration = _text("pbt-exploration.yml")
    assert re.search(r'HAUNTGRAPH_PBT_EXPLORE:\s*"1"', exploration)
    assert re.search(r"^on:\n  workflow_dispatch:", exploration, re.MULTILINE)
    assert not re.search(r"^\s+(push|pull_request|schedule):", exploration, re.MULTILINE)


def test_workflows_pin_actions_by_major_tag() -> None:
    for name in ("ci.yml", "pbt-exploration.yml"):
        for ref in re.findall(r"uses:\s*(\S+)", _text(name)):
            assert re.fullmatch(r"actions/[\w-]+@v\d+", ref), ref
