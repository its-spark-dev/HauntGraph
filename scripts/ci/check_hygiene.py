#!/usr/bin/env python3
"""Repository hygiene gate (stdlib only).

Fails (exit 1) if ``git ls-files`` contains tracked build/runtime artefacts, secrets
or oversized files. Every violation is printed as ``path:line: [rule] message``
(line 0 means a path-level rule). Usage::

    python scripts/ci/check_hygiene.py [--root DIR]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

#: Largest tracked file allowed, in bytes.
MAX_FILE_BYTES = 1_000_000

#: EXACT repo-relative paths whose *content* may contain secret-shaped strings.
#: Only content (secret) rules are waived, never path rules. Keep minimal.
CONTENT_ALLOWLIST: dict[str, str] = {
    # Redaction tests feed fake credentials (an `sk-...` key and AWS's published example
    # key id) to prove they are scrubbed from stored evidence. Both values are fake.
    "backend/tests/test_redaction.py": "fake secrets used to test redaction",
}

_DIR_COMPONENTS = {
    "node_modules": "tracked node_modules",
    ".venv": "tracked virtualenv",
    "venv": "tracked virtualenv",
    "site-packages": "tracked virtualenv/site-packages",
    "dist": "tracked build output",
    "build": "tracked build output",
    "__pycache__": "tracked __pycache__",
    ".hypothesis": "tracked .hypothesis database",
    ".pytest_cache": "tracked pytest cache",
    ".ruff_cache": "tracked ruff cache",
    ".hauntgraph-local": "tracked local evidence directory",
    "test-results": "tracked Playwright test-results",
    "playwright-report": "tracked Playwright report",
    "blob-report": "tracked Playwright blob report",
}
#: Repo-relative paths that must never be tracked (local, machine-specific configuration).
_FORBIDDEN_PATHS = {
    ".kiro/settings/mcp.json": "tracked local MCP configuration",
}
#: Screenshots/recordings are binary evidence of a local run, not source. Allowed only under
#: these repo-relative prefixes (documentation and static frontend assets).
_MEDIA_NAME = re.compile(r"\.(png|jpe?g|gif|webp|webm|mp4|mov)$", re.IGNORECASE)
_MEDIA_ALLOWED_PREFIXES = ("docs/", "frontend/public/", "frontend/src/assets/")
_DB_NAME = re.compile(r"\.(sqlite3?|db)(-wal|-shm|-journal)?$", re.IGNORECASE)
_KEYFILE_NAME = re.compile(r"(\.(pem|p12|pfx)$|^id_(rsa|dsa|ecdsa|ed25519)$)")

_CONTENT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("api-key-sk", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{20,}")),
    ("bearer-token", re.compile(r"Bearer [A-Za-z0-9._-]{20,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
)

Violation = tuple[str, int, str, str]  # path, line, rule, message


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout
    return [p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p]


def path_violations(rel: str) -> list[Violation]:
    parts = rel.split("/")
    name = parts[-1]
    found: list[Violation] = []
    for comp in parts[:-1]:
        if comp in _DIR_COMPONENTS:
            found.append((rel, 0, "artifact-dir", _DIR_COMPONENTS[comp]))
    if name == "pyvenv.cfg":
        found.append((rel, 0, "virtualenv", "tracked virtualenv marker"))
    if name.endswith((".pyc", ".pyo")):
        found.append((rel, 0, "bytecode", "tracked compiled Python"))
    if _DB_NAME.search(name):
        found.append((rel, 0, "database", "tracked SQLite/report database"))
    if "hauntgraph" in parts[:-1] and ({"reports", "slices"} & set(parts[:-1])):
        found.append((rel, 0, "report-db-dir", "tracked report/slice output directory"))
    if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
        found.append((rel, 0, "env-file", "tracked environment file"))
    if rel in _FORBIDDEN_PATHS:
        found.append((rel, 0, "forbidden-path", _FORBIDDEN_PATHS[rel]))
    if _MEDIA_NAME.search(name) and not rel.startswith(_MEDIA_ALLOWED_PREFIXES):
        found.append((rel, 0, "media-file", "tracked image/video outside allowed paths"))
    if _KEYFILE_NAME.search(name):
        found.append((rel, 0, "key-file", "tracked key/certificate file"))
    return found


def content_violations(rel: str, data: bytes) -> list[Violation]:
    if b"\0" in data[:8192]:
        return []  # binary
    found: list[Violation] = []
    text = data.decode("utf-8", "replace")
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in _CONTENT_RULES:
            if pattern.search(line):
                found.append((rel, lineno, rule, "secret-shaped string"))
    return found


def check(
    root: Path,
    files: list[str] | None = None,
    allowlist: dict[str, str] | None = None,
    max_bytes: int = MAX_FILE_BYTES,
) -> list[Violation]:
    allow = CONTENT_ALLOWLIST if allowlist is None else allowlist
    violations: list[Violation] = []
    for rel in tracked_files(root) if files is None else files:
        violations.extend(path_violations(rel))
        full = root / rel
        if not full.is_file():
            continue
        size = full.stat().st_size
        if size > max_bytes:
            violations.append((rel, 0, "large-file", f"{size} bytes exceeds {max_bytes}"))
            continue
        if rel in allow:  # exact path match only
            continue
        violations.extend(content_violations(rel, full.read_bytes()))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    root: Path = args.root.resolve()
    violations = check(root)
    for path, line, rule, msg in violations:
        print(f"{path}:{line}: [{rule}] {msg}")
    total = len(tracked_files(root))
    if violations:
        print(f"HYGIENE: FAIL ({len(violations)} violation(s) in {total} tracked files)")
        return 1
    print(f"HYGIENE: PASS ({total} tracked files checked, {len(CONTENT_ALLOWLIST)} allowlisted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
