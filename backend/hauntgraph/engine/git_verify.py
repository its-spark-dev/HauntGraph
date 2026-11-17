"""Git verification guard for Fix evidence (Task 13.2, Correction #4).

:func:`verify_fix_evidence` decides whether a before/after comparison may be
presented as a *proven development-time fix* (``verified_git``). That status
requires BOTH:

(a) a real source difference: ``before.source_digest != after.source_digest``; and
(b) an independently server-confirmed Git relationship: both commits resolve in
    a repository the server controls, they are distinct, the before commit is an
    ancestor of the after commit, and their trees differ.

Identical source digests short-circuit to ``unverified``
(``reexecution_no_new_fix``) BEFORE any Git call, whatever label or SHA the
client supplied. Everything else (unresolvable or malformed refs, missing repo,
no ancestry, label-only claims) is ``unverified``. ``unverified`` is a valid
comparison result, not an error.

Safety of Git invocation
------------------------
Client-supplied refs are never passed to a shell. Each ref must fully match
``^[0-9a-fA-F]{7,40}$`` (``re.fullmatch``, so a trailing newline is rejected)
before use. Git is invoked via ``subprocess.run`` with an argument LIST (never
``shell=True``) against a server-controlled ``repo_path`` using fixed command
forms, a timeout, and a minimal environment.

What this does NOT prove
------------------------
A verified Git relationship shows that the two recorded versions are related by
a real commit change. It does not prove the behaviour was repaired. The
behavioural outcome comes from the independent retest (verdicts of the before
and after executions), not from Git verification.

The four cases (rendered by Task 13.3) are exposed as :data:`FixCase`.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from hauntgraph.models.enums import FixEvidenceStatus
from hauntgraph.models.evidence import RunManifest

#: The four distinct fix cases from the design.
FixCase = Literal[
    "verified_development_fix",
    "existing_impls_compared",
    "recorded_historical",
    "reexecution_no_new_fix",
]

_SHA_RE = re.compile(r"[0-9a-fA-F]{7,40}")
_GIT_TIMEOUT_S = 10


@dataclass(frozen=True)
class FixEvidence:
    """Result of the Git verification guard."""

    #: ``verified_git`` only when both guard conditions hold; else ``unverified``.
    status: FixEvidenceStatus
    #: Which of the four design cases this comparison is.
    fix_case: FixCase
    #: The ref the client claimed (never trusted by itself).
    change_reference: str | None
    #: ``before.source_digest != after.source_digest`` (both present).
    source_changed: bool
    #: Whether the server confirmed the before->after Git relationship.
    git_confirmed: bool
    #: Short human-readable explanation of the decision.
    reason: str


def is_valid_sha(ref: object) -> bool:
    """Return True iff ``ref`` is a 7-40 char hex string (no other characters)."""
    return isinstance(ref, str) and _SHA_RE.fullmatch(ref) is not None


def _git(repo: str, *args: str) -> subprocess.CompletedProcess[str] | None:
    """Run a fixed-form git command in ``repo`` (argument list, no shell)."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "LC_ALL": "C",
    }
    try:
        return subprocess.run(  # noqa: S603 - fixed argv, validated inputs, no shell
            ["git", "-C", repo, *args],
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_S,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _resolve_commit(repo: str, sha: str) -> str | None:
    """Resolve a validated hex ``sha`` to a full commit id, or None."""
    proc = _git(repo, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")
    if proc is None or proc.returncode != 0:
        return None
    full = proc.stdout.strip()
    return full if re.fullmatch(r"[0-9a-f]{40}", full) else None


def confirm_git_relationship(
    repo_path: str | os.PathLike[str], before_ref: str, after_ref: str
) -> bool:
    """Server-side confirmation that ``before_ref`` -> ``after_ref`` is a real change.

    True only when both refs are valid hex SHAs that resolve to commits in
    ``repo_path``, differ, the before commit is an ancestor of the after commit,
    and the two trees differ.
    """
    if not (is_valid_sha(before_ref) and is_valid_sha(after_ref)):
        return False
    path = Path(repo_path)
    if not path.is_dir():
        return False
    repo = str(path)
    before = _resolve_commit(repo, before_ref)
    after = _resolve_commit(repo, after_ref)
    if before is None or after is None or before == after:
        return False
    ancestor = _git(repo, "merge-base", "--is-ancestor", before, after)
    if ancestor is None or ancestor.returncode != 0:
        return False
    diff = _git(repo, "diff", "--quiet", before, after)
    # `git diff --quiet` exits 1 when the trees differ.
    return diff is not None and diff.returncode == 1


def verify_fix_evidence(
    before: RunManifest,
    after: RunManifest,
    claimed_ref: str | None = None,
    *,
    repo_path: str | os.PathLike[str] | None = None,
    historical: bool = False,
) -> FixEvidence:
    """Compute server-verified fix evidence for a before/after manifest pair.

    The before commit is taken from ``before.change_reference`` and the after
    commit from ``claimed_ref`` (falling back to ``after.change_reference``).
    ``historical`` marks a comparison of two stored prior runs (case 3); it can
    never raise the status above ``unverified``.
    """
    ref = claimed_ref if claimed_ref is not None else after.change_reference

    # GUARD: identical (or both-missing-equal) source digests -> same implementation
    # rerun. Short-circuit BEFORE any Git work, regardless of client label/SHA.
    if before.source_digest == after.source_digest:
        return FixEvidence(
            status="unverified",
            fix_case="reexecution_no_new_fix",
            change_reference=ref,
            source_changed=False,
            git_confirmed=False,
            reason="identical source digests: re-execution of the same implementation, no new fix",
        )

    source_changed = before.source_digest is not None and after.source_digest is not None

    def _unverified(reason: str) -> FixEvidence:
        return FixEvidence(
            status="unverified",
            fix_case="recorded_historical" if historical else "existing_impls_compared",
            change_reference=ref,
            source_changed=source_changed,
            git_confirmed=False,
            reason=reason,
        )

    if not source_changed:
        return _unverified("source digest missing on a manifest; difference not established")
    if repo_path is None:
        return _unverified("no server-readable repository available to confirm the change")
    before_ref = before.change_reference
    if not before_ref or not ref:
        return _unverified("before and after Git references are both required")
    if not confirm_git_relationship(repo_path, before_ref, ref):
        return _unverified("Git relationship not confirmed by the server")

    return FixEvidence(
        status="verified_git",
        fix_case="verified_development_fix",
        change_reference=ref,
        source_changed=True,
        git_confirmed=True,
        reason="server confirmed before->after Git change; outcome comes from the retest",
    )


__all__ = [
    "FixCase",
    "FixEvidence",
    "confirm_git_relationship",
    "is_valid_sha",
    "verify_fix_evidence",
]
