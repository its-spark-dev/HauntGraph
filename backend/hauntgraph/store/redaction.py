"""Allowlist-first persistence + sensitive-pattern redaction (Task 15.1).

This module is the **pre-persistence privacy boundary** for evidence payloads
(R11.2, R11.3, R11.4). It is applied by the repository insert path *before* any
payload is written to the Evidence_Store, so a dropped or redacted value is
never present in storage in the first place — redaction is not a post-write
scrub.

Two layers, applied in order by :func:`redact_payload`:

1. **Allowlist-first field persistence (R11.2).** For each payload kind (keyed
   by Observation ``observation_type``, plus ``claim`` for an ExecutionClaim
   detail dict and a conservative ``default``), only fields named on the
   declared allowlist are kept. Every non-allowlisted field is **dropped**
   before the write, so it can never reach storage.

2. **Sensitive-pattern redaction (R11.3, defense-in-depth).** For a field that
   survives the allowlist, if its value matches one of the declared sensitive
   patterns below, the value is replaced with :data:`REDACTION_PLACEHOLDER`
   before the write. This is defense-in-depth: even an allowlisted field must
   not carry a secret into storage (R11.4 — no plaintext secrets).

The allowlist and the sensitive-pattern set are enumerated here, in one place,
so the privacy contract is auditable. The sets are intentionally small and
clear rather than exhaustive; the allowlist-first drop is the primary control
and pattern redaction is the backstop.
"""

from __future__ import annotations

import re
from typing import Any

#: The value written in place of any sensitive match. The original value is
#: never stored, so reading the raw DB cell back yields only this placeholder.
REDACTION_PLACEHOLDER = "[REDACTED]"

#: Per-payload-kind allowlist of persistable field names. A field absent from
#: the kind's set (falling back to ``default``) is DROPPED before write.
#:
#: Keyed by Observation ``observation_type`` plus ``claim`` (ExecutionClaim
#: detail) and ``default`` (anything else / unknown kind). Kept deliberately
#: narrow: scenario/verification payloads only need to carry the observed
#: state, not arbitrary tool internals.
ALLOWLIST: dict[str, frozenset[str]] = {
    "positive": frozenset(
        {"present", "row_count", "status", "value", "note", "source", "checked_at"}
    ),
    "provisional_negative": frozenset(
        {"present", "row_count", "status", "value", "note", "source", "checked_at"}
    ),
    "authoritative_negative": frozenset(
        {"present", "row_count", "status", "value", "note", "source", "checked_at"}
    ),
    "checker_error": frozenset({"error", "note", "source", "checked_at"}),
    "claim": frozenset({"note", "status", "reported", "detail", "message"}),
    "default": frozenset({"present", "row_count", "status", "value", "note", "source"}),
}

#: Declared sensitive-value patterns. A surviving allowlisted field whose value
#: matches any of these is replaced with :data:`REDACTION_PLACEHOLDER`. Small
#: and clear by design: API-key-like, bearer token, password-ish key names,
#: email addresses, and long hex/secret blobs.
_SENSITIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Bearer token, e.g. "Bearer abc123...".
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE),
    # API-key-like: common key prefixes followed by a long token.
    re.compile(r"\b(?:sk|pk|api|key|tok)[-_][A-Za-z0-9]{12,}", re.IGNORECASE),
    # AWS-style access key id.
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # Email address.
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    # Long hex/secret blob (32+ hex chars), e.g. a hashed secret or raw token.
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),
)

#: Field names that are always treated as secret-bearing regardless of value
#: shape — a password/secret/token field is redacted even if the value does not
#: match a value pattern (name-based defense-in-depth).
_SENSITIVE_KEY_NAMES: frozenset[str] = frozenset(
    {"password", "passwd", "secret", "token", "api_key", "apikey", "authorization", "credential"}
)


def _value_is_sensitive(value: Any) -> bool:
    """Return whether a stringifiable ``value`` matches a sensitive pattern."""
    if not isinstance(value, str):
        return False
    return any(pattern.search(value) for pattern in _SENSITIVE_PATTERNS)


def allowlist_for(kind: str) -> frozenset[str]:
    """Return the allowlisted field set for ``kind`` (falls back to default)."""
    return ALLOWLIST.get(kind, ALLOWLIST["default"])


def redact_payload(payload: dict[str, Any], kind: str) -> dict[str, Any]:
    """Return a storage-safe copy of ``payload`` for a payload of ``kind``.

    Allowlist-first (R11.2): only fields on :func:`allowlist_for` ``kind`` are
    kept; every other field is dropped. Then pattern redaction (R11.3, R11.4):
    any surviving field whose name is secret-bearing, or whose value matches a
    declared sensitive pattern, has its value replaced with
    :data:`REDACTION_PLACEHOLDER`. The input is not mutated.

    This is pure and must run BEFORE the payload is written to the store, so no
    dropped or sensitive value is ever persisted.
    """
    allowed = allowlist_for(kind)
    safe: dict[str, Any] = {}
    for field, value in payload.items():
        if field not in allowed:
            # Non-allowlisted field: dropped entirely before write (R11.2).
            continue
        if field.lower() in _SENSITIVE_KEY_NAMES or _value_is_sensitive(value):
            safe[field] = REDACTION_PLACEHOLDER
        else:
            safe[field] = value
    return safe


__all__ = [
    "ALLOWLIST",
    "REDACTION_PLACEHOLDER",
    "allowlist_for",
    "redact_payload",
]
