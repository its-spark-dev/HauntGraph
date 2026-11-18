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

import hashlib
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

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
    return _run_git(repo, args, text=True)


def _git_bytes(repo: str, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    """Like :func:`_git` but returns raw bytes (no newline translation)."""
    return _run_git(repo, args, text=False)


def _run_git(repo: str, args: tuple[str, ...], *, text: bool) -> Any:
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
            text=text,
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


#: Maps an implementation label to its repo-relative source path (server-side), or None.
SourcePathResolver = Callable[[str], "str | None"]

_SAFE_RELPATH_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")


def _safe_relpath(rel: str | None) -> str | None:
    """A repo-relative path with no ``..``, no leading ``-`` or ``/``; else None."""
    if rel is None or _SAFE_RELPATH_RE.fullmatch(rel) is None:
        return None
    if any(part in ("", ".", "..") for part in rel.split("/")):
        return None
    return rel


def blob_digest_at_commit(repo: str, commit: str, rel: str) -> str | None:
    """sha256 of ``rel`` as stored in the (full-SHA) ``commit``, or None if absent."""
    safe = _safe_relpath(rel)
    if safe is None or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        return None
    proc = _git_bytes(repo, "show", f"{commit}:{safe}")
    if proc is None or proc.returncode != 0:
        return None
    return hashlib.sha256(proc.stdout).hexdigest()


def head_commit_if_file_matches(
    repo_path: str | os.PathLike[str], rel: str | None, expected_digest: str
) -> tuple[str | None, str]:
    """Server-observed commit identity for a run.

    Returns ``(full HEAD sha, reason)`` ONLY when ``rel`` is stored at HEAD with bytes
    whose sha256 equals ``expected_digest`` (the digest of the working-tree file the run
    used), so the digest provably corresponds to that commit. Otherwise
    ``(None, reason)``.
    """
    path = Path(repo_path)
    if not path.is_dir():
        return None, "configured Git repository is not a directory"
    safe = _safe_relpath(rel)
    if safe is None:
        return None, "implementation source path unknown"
    repo = str(path)
    head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    full = head.stdout.strip() if head is not None and head.returncode == 0 else ""
    if re.fullmatch(r"[0-9a-f]{40}", full) is None:
        return None, "cannot resolve HEAD in the configured repository"
    at_head = blob_digest_at_commit(repo, full, safe)
    if at_head is None:
        return None, f"{safe} is not tracked at HEAD"
    if at_head != expected_digest:
        return None, f"{safe} differs from HEAD (uncommitted changes)"
    return full, f"{safe} is tracked and byte-identical at HEAD"


def _confirm(
    repo_path: str | os.PathLike[str],
    before_ref: str,
    after_ref: str,
    bindings: tuple[tuple[str | None, str | None], tuple[str | None, str | None]] | None = None,
) -> tuple[bool, str]:
    """Core of :func:`confirm_git_relationship`, with a human-readable reason.

    ``bindings`` is ``((before_rel, before_digest), (after_rel, after_digest))``; when
    given, the implementation file at each commit must hash to the recorded digest.
    """
    if not (is_valid_sha(before_ref) and is_valid_sha(after_ref)):
        return False, "Git relationship not confirmed by the server"
    path = Path(repo_path)
    if not path.is_dir():
        return False, "Git relationship not confirmed by the server"
    repo = str(path)
    before = _resolve_commit(repo, before_ref)
    after = _resolve_commit(repo, after_ref)
    if before is None or after is None or before == after:
        return False, "Git relationship not confirmed by the server"
    ancestor = _git(repo, "merge-base", "--is-ancestor", before, after)
    if ancestor is None or ancestor.returncode != 0:
        return False, "Git relationship not confirmed by the server"
    diff = _git(repo, "diff", "--quiet", before, after)
    # `git diff --quiet` exits 1 when the trees differ.
    if diff is None or diff.returncode != 1:
        return False, "Git relationship not confirmed by the server"
    if bindings is not None:
        for side, commit, (rel, digest) in (
            ("before", before, bindings[0]),
            ("after", after, bindings[1]),
        ):
            safe = _safe_relpath(rel)
            if safe is None or digest is None:
                return False, f"{side} implementation source path is unknown; digest not bound"
            actual = blob_digest_at_commit(repo, commit, safe)
            if actual is None:
                return False, f"{side} implementation file {safe} is absent at the {side} commit"
            if actual != digest:
                return False, (f"{side} source digest does not match {safe} at the {side} commit")
    return True, "ok"


def confirm_git_relationship(
    repo_path: str | os.PathLike[str],
    before_ref: str,
    after_ref: str,
    bindings: tuple[tuple[str | None, str | None], tuple[str | None, str | None]] | None = None,
) -> bool:
    """Server-side confirmation that ``before_ref`` -> ``after_ref`` is a real change.

    True only when both refs are valid hex SHAs that resolve to commits in
    ``repo_path``, differ, the before commit is an ancestor of the after commit,
    and the two trees differ. When ``bindings`` is given, the implementation file at
    each commit must also hash to the manifest's recorded source digest.
    """
    return _confirm(repo_path, before_ref, after_ref, bindings)[0]


def verify_fix_evidence(
    before: RunManifest,
    after: RunManifest,
    claimed_ref: str | None = None,
    *,
    repo_path: str | os.PathLike[str] | None = None,
    historical: bool = False,
    source_path_for_label: SourcePathResolver | None = None,
) -> FixEvidence:
    """Compute server-verified fix evidence for a before/after manifest pair.

    The before commit is taken from ``before.change_reference`` and the after
    commit from ``claimed_ref`` (falling back to ``after.change_reference``).
    ``historical`` marks a comparison of two stored prior runs (case 3); it can
    never raise the status above ``unverified``.

    When ``source_path_for_label`` (a server-side label -> repo-relative path map) is
    given, the guard also requires the implementation file at the before commit to hash
    to ``before.source_digest`` and at the after commit to ``after.source_digest``. An
    unknown label or a file absent at a commit yields ``unverified``. The path is never
    taken from the client.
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
    bindings = None
    if source_path_for_label is not None:
        bindings = (
            (source_path_for_label(before.implementation_version_label), before.source_digest),
            (source_path_for_label(after.implementation_version_label), after.source_digest),
        )
    confirmed, why = _confirm(repo_path, before_ref, ref, bindings)
    if not confirmed:
        return _unverified(why)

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
    "SourcePathResolver",
    "blob_digest_at_commit",
    "confirm_git_relationship",
    "head_commit_if_file_matches",
    "is_valid_sha",
    "verify_fix_evidence",
]
