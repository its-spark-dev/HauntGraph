"""Shared helpers for the HauntGraph CI gates (stdlib only)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DEMO_MODULE = "hauntgraph.orchestration.phantom_success_slice"

#: Env var names that look like credentials or HauntGraph configuration. They are
#: removed from every gate subprocess so the demo cannot reach a paid service and
#: its outcome cannot depend on ambient configuration.
_SENSITIVE_NAME = re.compile(
    r"(API_?KEY|_TOKEN$|^TOKEN$|SECRET|PASSWORD|CREDENTIAL|^HAUNTGRAPH_|^AWS_|^AZURE_|"
    r"^OPENAI_|^ANTHROPIC_|^GOOGLE_|^GEMINI_|^COHERE_|^MISTRAL_|^GROQ_|^HF_|^HUGGINGFACE)",
    re.IGNORECASE,
)


def clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return ``os.environ`` minus credential-like and ``HAUNTGRAPH_*`` variables."""
    env = {k: v for k, v in os.environ.items() if not _SENSITIVE_NAME.search(k)}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONHASHSEED"] = "0"
    if extra:
        env.update(extra)
    return env


def default_python() -> str:
    """The interpreter used to run the demo: ``$HAUNTGRAPH_CI_PYTHON`` or this one."""
    return os.environ.get("HAUNTGRAPH_CI_PYTHON") or sys.executable


def run(cmd: list[str], *, cwd: Path, env: dict[str, str], timeout: int = 180):
    return subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False
    )
