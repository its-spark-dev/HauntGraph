"""Task 13.1 — manifest equivalence (engine/equivalence.py).

* equivalent manifests (all six equivalence fields equal, differing only in
  implementation/source identifiers) compare EQUIVALENT;
* a one-field difference in EACH of the six equivalence fields compares
  NON-equivalent (parametrized over the six);
* a difference limited to implementation_version_label / source_digest /
  change_reference compares EQUIVALENT;
* the canonical digest is stable/deterministic across repeated computation and
  insensitive to dict key / attribute insertion order.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hauntgraph.engine.equivalence import (
    EQUIVALENCE_FIELDS,
    canonical_json,
    check_equivalence,
    field_digest,
)
from hauntgraph.models.evidence import RunManifest

CREATED = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


def _manifest(**overrides) -> RunManifest:
    base = dict(
        execution_id="exc_before",
        task_identity="task-xyz",
        contract_id="ctr_abc",
        contract_version="1",
        logical_input_digest="lid_sha256_aaa",
        fault_config_digest="fcd_sha256_bbb",
        fault_seed=42,
        implementation_version_label="buggy",
        source_digest="src_sha256_before",
        change_reference=None,
        report_db_identity="run-uuid-before",
        created_at=CREATED,
    )
    base.update(overrides)
    return RunManifest(**base)


def test_all_six_equal_differing_only_in_impl_is_equivalent() -> None:
    """Six equivalence fields equal, impl/source differ → EQUIVALENT."""
    before = _manifest()
    after = _manifest(
        execution_id="exc_after",
        implementation_version_label="corrected",  # excluded
        source_digest="src_sha256_after",  # excluded
        change_reference="abc123def",  # excluded
        report_db_identity="run-uuid-after",  # not in equivalence set
    )
    result = check_equivalence(before, after)
    assert result.equivalent is True
    assert all(result.field_matches.values())
    # Equivalent sides share the same canonical digest.
    assert result.before_digest.digest == result.after_digest.digest


@pytest.mark.parametrize(
    ("field_name", "changed_value"),
    [
        ("task_identity", "task-OTHER"),
        ("contract_id", "ctr_OTHER"),
        ("contract_version", "2"),
        ("logical_input_digest", "lid_sha256_DIFFERENT"),
        ("fault_config_digest", "fcd_sha256_DIFFERENT"),
        ("fault_seed", 99),
    ],
)
def test_one_field_difference_in_each_equivalence_field_is_non_equivalent(
    field_name: str, changed_value: object
) -> None:
    """A single differing equivalence field (each of the six) → NON-equivalent."""
    assert field_name in EQUIVALENCE_FIELDS
    before = _manifest()
    after = _manifest(execution_id="exc_after", **{field_name: changed_value})

    result = check_equivalence(before, after)
    assert result.equivalent is False
    # Exactly the changed field fails; the other five still match.
    assert result.field_matches[field_name] is False
    others = [v for k, v in result.field_matches.items() if k != field_name]
    assert all(others)
    # Non-equivalent sides have DIFFERENT canonical digests.
    assert result.before_digest.digest != result.after_digest.digest


def test_only_excluded_fields_differ_is_equivalent() -> None:
    """Differences limited to impl/source identifiers → EQUIVALENT."""
    before = _manifest(
        implementation_version_label="buggy",
        source_digest="src_A",
        change_reference=None,
    )
    after = _manifest(
        execution_id="exc_after",
        implementation_version_label="corrected",
        source_digest="src_B",
        change_reference="sha-xyz",
    )
    result = check_equivalence(before, after)
    assert result.equivalent is True
    assert result.before_digest.digest == result.after_digest.digest


def test_canonical_digest_is_deterministic_across_repeated_computation() -> None:
    """Repeated digest computation on the same fields is byte-stable."""
    manifest = _manifest()
    d1 = field_digest(manifest)
    d2 = field_digest(manifest)
    assert d1.digest == d2.digest
    assert d1.canonical_json == d2.canonical_json
    # Only the six equivalence fields appear in the canonical JSON.
    for excluded in ("implementation_version_label", "source_digest", "change_reference"):
        assert excluded not in d1.canonical_json


def test_canonical_digest_insensitive_to_attribute_order() -> None:
    """Two manifests built with different field insertion orders digest equally.

    The canonical form fixes field selection + sorts keys, so construction order
    cannot change the digest.
    """
    a = RunManifest(
        execution_id="exc_1",
        task_identity="t",
        contract_id="ctr_1",
        contract_version="1",
        logical_input_digest="lid",
        fault_config_digest="fcd",
        fault_seed=7,
        implementation_version_label="impl",
        report_db_identity="run-1",
        created_at=CREATED,
    )
    # Same six equivalence-field values, different construction/kwarg order and
    # different EXCLUDED values — must digest identically.
    b = RunManifest(
        fault_seed=7,
        contract_version="1",
        task_identity="t",
        logical_input_digest="lid",
        contract_id="ctr_1",
        fault_config_digest="fcd",
        execution_id="exc_2",
        implementation_version_label="DIFFERENT_impl",
        source_digest="DIFFERENT_src",
        change_reference="DIFFERENT_ref",
        report_db_identity="run-2",
        created_at=CREATED,
    )
    assert canonical_json(a) == canonical_json(b)
    assert field_digest(a).digest == field_digest(b).digest
    assert check_equivalence(a, b).equivalent is True


def test_result_exposes_per_field_detail_and_both_digests() -> None:
    """The structured result carries per-field detail + each side's digest."""
    before = _manifest()
    after = _manifest(execution_id="exc_after", fault_seed=1234)
    result = check_equivalence(before, after)

    # per-field detail covers all six fields, in canonical order.
    assert [d.field for d in result.field_details] == list(EQUIVALENCE_FIELDS)
    seed_detail = next(d for d in result.field_details if d.field == "fault_seed")
    assert seed_detail.before == 42
    assert seed_detail.after == 1234
    assert seed_detail.matches is False
    # both canonical digests are surfaced for Task 13.3.
    assert result.before_digest.digest and result.after_digest.digest
    assert len(result.before_digest.digest) == 64  # sha256 hex
