#!/usr/bin/env python3
"""No-paid-LLM gate (stdlib only).

Three independent checks:

1. DEPENDENCIES: ``backend/pyproject.toml`` and ``frontend/package.json`` (plus the
   ``package-lock.json`` package names) must not list a paid-LLM/agent SDK.
2. STATIC: every ``*.py`` under ``backend/hauntgraph`` is parsed with ``ast``; no import
   of a denied module and no string literal naming a paid-LLM API host.
3. RUNTIME: the Phantom_Success demo runs in a subprocess under
   ``scripts/ci/offline_run.py`` (all socket entry points raise and are recorded) with
   credential-like env vars removed. It must exit 0 with ZERO network attempts.

    python scripts/ci/no_paid_llm_gate.py [--root DIR] [--python PY] [--skip-runtime]
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import tempfile
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

#: Python distribution names (normalised: lowercase, ``_``/``.`` -> ``-``).
DENIED_PY_PACKAGES = frozenset(
    {
        "openai", "anthropic", "cohere", "google-generativeai", "google-genai",
        "google-cloud-aiplatform", "vertexai", "mistralai", "groq", "together",
        "replicate", "litellm", "llama-index", "llamaindex", "huggingface-hub",
        "boto3-bedrock", "amazon-bedrock", "langchain-aws", "ollama", "openrouter",
        "ai21", "fireworks-ai", "perplexity", "xai-sdk", "dashscope", "autogen",
        "pyautogen", "crewai", "semantic-kernel", "haystack-ai", "dspy", "dspy-ai",
    }
)  # fmt: skip
#: Name prefixes denied for Python distributions.
DENIED_PY_PREFIXES = ("langchain", "llama-index")
#: npm package names; entries ending in ``/`` deny a whole scope.
DENIED_NPM_PACKAGES = frozenset(
    {
        "openai", "@anthropic-ai/sdk", "@google/generative-ai", "@google/genai",
        "cohere-ai", "@mistralai/mistralai", "groq-sdk", "together-ai", "replicate",
        "langchain", "llamaindex", "litellm", "@huggingface/inference", "ai",
        "@anthropic-ai/", "@langchain/", "@ai-sdk/", "@aws-sdk/client-bedrock",
        "@aws-sdk/client-bedrock-runtime", "@google-cloud/vertexai",
        "@google-cloud/aiplatform", "ollama", "openrouter",
    }
)  # fmt: skip
#: Importable top-level / dotted module names (a name matches itself and submodules).
DENIED_PY_MODULES = frozenset(
    {
        "openai", "anthropic", "cohere", "google.generativeai", "google.genai",
        "google.cloud.aiplatform", "vertexai", "mistralai", "groq", "together",
        "replicate", "litellm", "llama_index", "llamaindex", "langchain",
        "langchain_core", "langchain_community", "langchain_openai",
        "langchain_anthropic", "huggingface_hub", "ollama", "openrouter", "ai21",
        "fireworks", "xai_sdk", "dashscope", "autogen", "crewai", "semantic_kernel",
        "haystack", "dspy",
    }
)  # fmt: skip
#: Host substrings of known paid-LLM HTTP APIs.
DENIED_HOSTS = (
    "api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com",
    "aiplatform.googleapis.com", "api.cohere.ai", "api.cohere.com", "api.mistral.ai",
    "api.groq.com", "api.together.xyz", "api.together.ai", "api.replicate.com",
    "api-inference.huggingface.co", "router.huggingface.co", "bedrock-runtime.",
    "api.x.ai", "api.perplexity.ai", "api.deepseek.com", "openrouter.ai",
    "api.fireworks.ai", "openai.azure.com",
)  # fmt: skip

Finding = tuple[str, str]  # location, message


def _norm_py(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def py_package_denied(name: str) -> bool:
    n = _norm_py(name)
    return n in DENIED_PY_PACKAGES or any(n.startswith(p) for p in DENIED_PY_PREFIXES)


def npm_package_denied(name: str) -> bool:
    name = name.lower()
    if name in DENIED_NPM_PACKAGES:
        return True
    return any(d.endswith("/") and name.startswith(d) for d in DENIED_NPM_PACKAGES) or any(
        name.startswith(d + "/") for d in ("@aws-sdk/client-bedrock",)
    )


def module_denied(module: str) -> bool:
    return any(module == m or module.startswith(m + ".") for m in DENIED_PY_MODULES)


def scan_pyproject(path: Path) -> list[Finding]:
    if not path.is_file():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    specs = list(project.get("dependencies", []))
    for extra in project.get("optional-dependencies", {}).values():
        specs.extend(extra)
    for group in data.get("dependency-groups", {}).values():
        specs.extend(s for s in group if isinstance(s, str))
    out: list[Finding] = []
    for spec in specs:
        m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
        if m and py_package_denied(m.group(1)):
            out.append((str(path), f"denied Python dependency {m.group(1)!r}"))
    return out


def scan_package_json(path: Path) -> list[Finding]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    out: list[Finding] = []
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        for name in data.get(section, {}):
            if npm_package_denied(name):
                out.append((str(path), f"denied npm dependency {name!r} in {section}"))
    return out


def scan_lockfile(path: Path) -> list[Finding]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    names = {k.split("node_modules/")[-1] for k in data.get("packages", {}) if k}
    names |= set(data.get("dependencies", {}))
    return [(str(path), f"denied npm package {n!r} in lockfile") for n in sorted(names)
            if npm_package_denied(n)]  # fmt: skip


def scan_python_source(root: Path) -> list[Finding]:
    out: list[Finding] = []
    for py in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError as exc:
            out.append((str(py), f"cannot parse: {exc}"))
            continue
        for node in ast.walk(tree):
            where = f"{py}:{getattr(node, 'lineno', 0)}"
            if isinstance(node, ast.Import):
                out.extend(
                    (where, f"imports denied module {a.name!r}")
                    for a in node.names
                    if module_denied(a.name)
                )
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                if any(module_denied(n) for n in names):
                    out.append((where, f"imports denied module {node.module!r}"))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                for host in DENIED_HOSTS:
                    if host in node.value.lower():
                        out.append((where, f"string literal references paid-LLM host {host!r}"))
    return out


def scan_static(root: Path) -> list[Finding]:
    return [
        *scan_pyproject(root / "backend" / "pyproject.toml"),
        *scan_package_json(root / "frontend" / "package.json"),
        *scan_lockfile(root / "frontend" / "package-lock.json"),
        *scan_python_source(root / "backend" / "hauntgraph"),
    ]


def run_offline_demo(python: str, root: Path) -> tuple[int, list[str], str]:
    """Run the demo offline; return ``(exit_code, network_attempts, combined_output)``."""
    runner = Path(__file__).resolve().parent / "offline_run.py"
    with tempfile.TemporaryDirectory(prefix="hg_offline_") as tmp:
        log = Path(tmp) / "net.jsonl"
        db = Path(tmp) / "evidence.sqlite3"
        proc = _common.run(
            [python, str(runner), "--log", str(log), "-m", _common.DEMO_MODULE,
             "--db", str(db)],
            cwd=root / "backend",
            env=_common.clean_env(),
        )  # fmt: skip
        attempts = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return proc.returncode, attempts, proc.stdout + proc.stderr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=_common.REPO_ROOT)
    parser.add_argument("--python", default=_common.default_python())
    parser.add_argument("--skip-runtime", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()

    failed = False
    static = scan_static(root)
    for loc, msg in static:
        print(f"{loc}: {msg}")
    if static:
        failed = True
    print(f"no-paid-llm static scan: {'FAIL' if static else 'ok'} ({len(static)} finding(s))")

    if not args.skip_runtime:
        code, attempts, output = run_offline_demo(args.python, root)
        for line in attempts:
            print(f"network attempt: {line}")
        if code != 0:
            print(output[-2000:])
        print(f"no-paid-llm runtime: demo exit={code}, network attempts={len(attempts)}")
        if code != 0 or attempts:
            failed = True
    print(f"NO-PAID-LLM: {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
