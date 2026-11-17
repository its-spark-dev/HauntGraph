"""Manifest-based equivalence check (Task 13.1).

This module implements the design's deterministic before/after equivalence
comparison over **server-stored** :class:`~hauntgraph.models.evidence.RunManifest`
records. Equivalence is computed by reading the two manifests (read from the
Evidence_Store by the caller) and comparing recorded fields directly — the
client NEVER supplies equivalence as free text, and no client-supplied
equivalence flag is ever trusted.

**Equivalence set (all must match).** Two manifests are equivalent IFF ALL of
these six fields are equal:

* ``task_identity``
* ``contract_id``
* ``contract_version``
* ``logical_input_digest``
* ``fault_config_digest``
* ``fault_seed``

**Excluded from equivalence (may differ).** ``implementation_version_label``,
``source_digest``, and ``change_reference`` are implementation/source
identifiers — differing in them is the whole point of a Fix, so they are
explicitly excluded from the equivalence decision.

**Canonical representation + deterministic digest.** Each manifest's equivalence
fields are reduced to a DOCUMENTED canonical JSON string:

* only the six equivalence fields appear, in the fixed order
  :data:`EQUIVALENCE_FIELDS`;
* keys are sorted (``sort_keys=True``) and separators are stable
  (``(",", ":")``) with no insignificant whitespace;
* ``fault_seed`` is serialized as a JSON number, the rest as JSON strings.

The canonical JSON is hashed with SHA-256 to yield a reproducible, auditable
:attr:`FieldDigest.digest`. Because the canonical form fixes field selection and
key order, the digest is insensitive to attribute/dict insertion order, so two
manifests equal on the six fields always produce the SAME digest. Equivalence is
therefore decidable either per-field or as a single digest comparison; both are
surfaced so Task 13.3 can present *why* a comparison is (not) equivalent.

Scope note: this is the manifest equivalence check ONLY. The Git verification
guard (Task 13.2 ``verify_fix_evidence``) and the ``/fix-retest`` response matrix
(Task 13.3) are intentionally NOT implemented here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from hauntgraph.models.evidence import RunManifest

#: The six fields that define equivalence, in a FIXED canonical order. Only
#: these appear in the canonical JSON; implementation/source identifiers
#: (``implementation_version_label``, ``source_digest``, ``change_reference``)
#: are deliberately excluded.
EQUIVALENCE_FIELDS: tuple[str, ...] = (
    "task_identity",
    "contract_id",
    "contract_version",
    "logical_input_digest",
    "fault_config_digest",
    "fault_seed",
)

#: Fields explicitly EXCLUDED from the equivalence decision (documentation /
#: introspection aid; never read by the comparison).
EXCLUDED_FIELDS: tuple[str, ...] = (
    "implementation_version_label",
    "source_digest",
    "change_reference",
)


@dataclass(frozen=True)
class FieldMatch:
    """Per-field comparison detail for one equivalence field."""

    #: The equivalence field name.
    field: str
    #: The ``before`` manifest's value for this field.
    before: object
    #: The ``after`` manifest's value for this field.
    after: object
    #: Whether the two values are equal.
    matches: bool


@dataclass(frozen=True)
class FieldDigest:
    """The canonical JSON + SHA-256 digest of one manifest's equivalence fields."""

    #: The documented canonical JSON string (sorted keys, stable separators).
    canonical_json: str
    #: The SHA-256 hex digest of :attr:`canonical_json`.
    digest: str


@dataclass(frozen=True)
class EquivalenceResult:
    """Structured result of an equivalence comparison (for Task 13.3 to surface).

    :attr:`equivalent` is ``True`` iff every equivalence field matches (which is
    exactly when the two canonical digests are equal). The per-field detail and
    each side's canonical digest make the decision fully auditable.
    """

    #: True iff all six equivalence fields match.
    equivalent: bool
    #: Per-field pass/fail, keyed by field name.
    field_matches: dict[str, bool]
    #: Full per-field comparison detail, in canonical field order.
    field_details: list[FieldMatch]
    #: Canonical JSON + SHA-256 digest of the ``before`` manifest's fields.
    before_digest: FieldDigest
    #: Canonical JSON + SHA-256 digest of the ``after`` manifest's fields.
    after_digest: FieldDigest


def _equivalence_values(manifest: RunManifest) -> dict[str, object]:
    """Extract exactly the six equivalence-field values from ``manifest``.

    Pulls only :data:`EQUIVALENCE_FIELDS`; implementation/source identifiers are
    never read, so they cannot influence equivalence or the digest.
    """
    return {name: getattr(manifest, name) for name in EQUIVALENCE_FIELDS}


def canonical_json(manifest: RunManifest) -> str:
    """Return the documented canonical JSON for ``manifest``'s equivalence fields.

    Deterministic by construction: only the six equivalence fields are included,
    keys are sorted, and separators are stable with no insignificant whitespace.
    Attribute/dict insertion order cannot change the output.
    """
    values = _equivalence_values(manifest)
    return json.dumps(values, sort_keys=True, separators=(",", ":"))


def field_digest(manifest: RunManifest) -> FieldDigest:
    """Compute the canonical JSON + SHA-256 digest of ``manifest``'s fields."""
    canonical = canonical_json(manifest)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return FieldDigest(canonical_json=canonical, digest=digest)


def check_equivalence(before: RunManifest, after: RunManifest) -> EquivalenceResult:
    """Compare two server-stored manifests for equivalence (Task 13.1).

    Equivalent IFF all six :data:`EQUIVALENCE_FIELDS` match. Implementation and
    source identifiers are excluded and may differ. Returns a structured
    :class:`EquivalenceResult` carrying per-field detail and each side's
    canonical digest. No client-supplied equivalence flag is consulted.
    """
    before_values = _equivalence_values(before)
    after_values = _equivalence_values(after)

    details: list[FieldMatch] = []
    field_matches: dict[str, bool] = {}
    for name in EQUIVALENCE_FIELDS:
        b = before_values[name]
        a = after_values[name]
        matches = b == a
        field_matches[name] = matches
        details.append(FieldMatch(field=name, before=b, after=a, matches=matches))

    before_fd = field_digest(before)
    after_fd = field_digest(after)

    # All-fields-match is equivalent to equal canonical digests; assert the two
    # agree so the digest stays a faithful, auditable summary of the decision.
    equivalent = all(field_matches.values())
    assert equivalent == (before_fd.digest == after_fd.digest)

    return EquivalenceResult(
        equivalent=equivalent,
        field_matches=field_matches,
        field_details=details,
        before_digest=before_fd,
        after_digest=after_fd,
    )


__all__ = [
    "EQUIVALENCE_FIELDS",
    "EXCLUDED_FIELDS",
    "EquivalenceResult",
    "FieldDigest",
    "FieldMatch",
    "canonical_json",
    "check_equivalence",
    "field_digest",
]
