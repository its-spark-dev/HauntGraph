"""Task 11.1 property tests: manifest equivalence, fix evidence, fixture labelling (P-F, P-G).

Invariants covered:

* P-F  RunManifest equivalence holds IFF the six equivalence fields match, whatever
  differs in implementation_version_label / source_digest / change_reference; the
  canonical digest ignores key order/representation; changing exactly one
  equivalence field flips the result and names that field; self-equivalence and
  symmetry hold. ``verify_fix_evidence`` never returns ``verified_git`` for equal
  source digests (any labels/SHAs/refs, hex or not) and never for a nonexistent
  repository path; a positive control proves the guard is not vacuous.
* P-G  Fixture labelling is never silently lost: for random executions and random
  inserts through the generic and trusted paths with random explicit/None
  ``is_fixture``, the stored/read-back value equals the execution's or the insert
  is rejected with FixtureClassificationError (store untouched); the provenance
  MAC verifies for stored trusted rows and fails when ``is_fixture`` is flipped;
  ``scenario_evidence_is_fixture`` is True iff the execution and all its
  observations are fixtures.
"""

from __future__ import annotations

import json
import random
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hauntgraph.engine.equivalence import (
    EQUIVALENCE_FIELDS,
    canonical_json,
    check_equivalence,
    field_digest,
)
from hauntgraph.engine.git_verify import verify_fix_evidence
from hauntgraph.faultlab import scenario_evidence_is_fixture
from hauntgraph.models.evidence import RunManifest
from hauntgraph.store.repository import FixtureClassificationError
from hypothesis import given
from hypothesis import strategies as st

from tests.hypothesis_strategies import T0, build_world, make_condition, ms, prop_settings
from tests.trusted_fixtures import trusted_observation, untrusted_observation

# ---------------------------------------------------------------------------
# P-F: manifest equivalence
# ---------------------------------------------------------------------------

_word = st.one_of(st.sampled_from(("a", "b", "c")), st.text(min_size=1, max_size=6))
_opt_word = st.one_of(st.none(), _word)
_hex = st.text(alphabet="0123456789abcdef", min_size=7, max_size=40)
_when = datetime(2025, 1, 1, tzinfo=UTC)


@st.composite
def manifests(draw) -> RunManifest:
    return RunManifest(
        execution_id=draw(_word),
        task_identity=draw(_word),
        contract_id=draw(_word),
        contract_version=draw(_word),
        logical_input_digest=draw(_word),
        fault_config_digest=draw(_word),
        fault_seed=draw(st.integers(-3, 3)),
        implementation_version_label=draw(_word),
        source_digest=draw(_opt_word),
        change_reference=draw(_opt_word),
        report_db_identity=draw(_word),
        created_at=_when,
    )


def _bump(manifest: RunManifest, name: str) -> RunManifest:
    """A copy whose single field ``name`` is guaranteed different."""
    value = getattr(manifest, name)
    new = value + 1 if isinstance(value, int) else f"{value}~"
    return manifest.model_copy(update={name: new})


# Feature: hauntgraph-core, Property 27: Fix-and-Retest equivalence (six-field rule)
@prop_settings(100)
@given(
    before=manifests(),
    changed=st.sets(st.sampled_from(EQUIVALENCE_FIELDS)),
    other=manifests(),
    perm_seed=st.integers(0, 2**31),
)
def test_equivalence_iff_six_fields_match(before, changed, other, perm_seed):
    # ``after`` shares every equivalence field with ``before`` except those in ``changed``;
    # the three excluded fields (and ids/report identity) are taken from an unrelated manifest.
    after = before.model_copy(
        update={
            "implementation_version_label": other.implementation_version_label,
            "source_digest": other.source_digest,
            "change_reference": other.change_reference,
            "report_db_identity": other.report_db_identity,
        }
    )
    for name in changed:
        after = _bump(after, name)

    result = check_equivalence(before, after)
    assert result.equivalent == (not changed)
    assert {f for f, ok in result.field_matches.items() if not ok} == changed
    assert tuple(result.field_matches) == EQUIVALENCE_FIELDS
    # Digest is a faithful summary of the decision, and symmetric.
    assert (result.before_digest.digest == result.after_digest.digest) == result.equivalent
    assert check_equivalence(after, before).equivalent == result.equivalent
    assert check_equivalence(before, before).equivalent  # reflexive
    assert check_equivalence(after, after).equivalent

    # Differences in the excluded fields never move the digest.
    assert (
        field_digest(before).digest
        == field_digest(
            before.model_copy(
                update={
                    "implementation_version_label": other.implementation_version_label,
                    "source_digest": other.source_digest,
                    "change_reference": other.change_reference,
                }
            )
        ).digest
    )

    # Representation independence: rebuilding from a shuffled key order, or from JSON
    # round-tripped data, gives the same canonical form.
    items = list(before.model_dump().items())
    random.Random(perm_seed).shuffle(items)
    rebuilt = RunManifest(**dict(items))
    assert canonical_json(rebuilt) == canonical_json(before)
    assert RunManifest.model_validate_json(before.model_dump_json()) == before
    assert json.loads(canonical_json(before)).keys() == set(EQUIVALENCE_FIELDS)


# Feature: hauntgraph-core, Property 27: Fix-and-Retest equivalence (six-field rule)
@prop_settings(100)
@given(before=manifests(), field=st.sampled_from(EQUIVALENCE_FIELDS), other=manifests())
def test_changing_exactly_one_equivalence_field_flips_and_names_it(before, field, other):
    base = before.model_copy(update={"source_digest": other.source_digest})
    assert check_equivalence(before, base).equivalent
    flipped = _bump(base, field)
    result = check_equivalence(before, flipped)
    assert not result.equivalent
    assert [f for f, ok in result.field_matches.items() if not ok] == [field]
    detail = next(d for d in result.field_details if d.field == field)
    assert (detail.before, detail.after) == (getattr(before, field), getattr(flipped, field))
    assert result.before_digest.digest != result.after_digest.digest


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(  # noqa: S603, S607 - fixed argv in a throwaway repo
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return proc.stdout.strip()


@pytest.fixture(scope="module")
def git_repo(tmp_path_factory):
    """A throwaway two-commit Git repository (module scope: built once)."""
    repo = tmp_path_factory.mktemp("fixgit")
    _git(repo, "init", "-q")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("commit.gpgsign", "false")):
        _git(repo, "config", k, v)
    (repo / "f.txt").write_text("one\n")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-q", "-m", "before")
    first = _git(repo, "rev-parse", "HEAD")
    (repo / "f.txt").write_text("two\n")
    _git(repo, "commit", "-q", "-am", "after")
    return repo, first, _git(repo, "rev-parse", "HEAD")


def _pair(label_b, label_a, digest_b, digest_a, ref_b, ref_a) -> tuple[RunManifest, RunManifest]:
    common = dict(
        execution_id="exe_x",
        task_identity="t",
        contract_id="c",
        contract_version="1",
        logical_input_digest="i",
        fault_config_digest="f",
        fault_seed=1,
        report_db_identity="r",
        created_at=_when,
    )
    before = RunManifest(
        **common,
        implementation_version_label=label_b,
        source_digest=digest_b,
        change_reference=ref_b,
    )
    after = RunManifest(
        **common,
        implementation_version_label=label_a,
        source_digest=digest_a,
        change_reference=ref_a,
    )
    return before, after


_ref = st.one_of(st.none(), _hex, st.text(max_size=45), st.just("HEAD"), st.just("main"))


# Feature: hauntgraph-core, Property 29: A genuine Fix requires server-verifiable Git evidence
@prop_settings(100)
@given(
    label_b=_word,
    label_a=_word,
    digest=_opt_word,
    ref_b=_ref,
    ref_a=_ref,
    claimed=_ref,
    historical=st.booleans(),
    where=st.sampled_from(("real", "missing", "none")),
    data=st.data(),
)
def test_equal_source_digests_are_never_verified_git(
    git_repo, label_b, label_a, digest, ref_b, ref_a, claimed, historical, where, data
):
    repo, first, second = git_repo
    real = st.sampled_from((first, second, first[:8], second[:12]))
    ref_b = data.draw(st.one_of(st.just(ref_b), real))
    ref_a = data.draw(st.one_of(st.just(ref_a), real))
    claimed = data.draw(st.one_of(st.just(claimed), real))
    path = {"real": repo, "missing": repo / "does" / "not" / "exist", "none": None}[where]
    before, after = _pair(label_b, label_a, digest, digest, ref_b, ref_a)
    result = verify_fix_evidence(before, after, claimed, repo_path=path, historical=historical)
    assert result.status == "unverified"
    assert result.fix_case == "reexecution_no_new_fix"
    assert not result.source_changed and not result.git_confirmed


# Feature: hauntgraph-core, Property 29: A genuine Fix requires server-verifiable Git evidence
@prop_settings(100)
@given(
    label_b=_word,
    label_a=_word,
    ref_b=_ref,
    claimed=_ref,
    use_real_refs=st.booleans(),
    missing=st.sampled_from(("missing", "none")),
)
def test_nonexistent_repo_path_is_never_verified_git(
    git_repo, label_b, label_a, ref_b, claimed, use_real_refs, missing
):
    repo, first, second = git_repo
    if use_real_refs:
        ref_b, claimed = first, second
    path = repo / "no" / "such" / "repo" if missing == "missing" else None
    before, after = _pair(label_b, label_a, "digest-1", "digest-2", ref_b, claimed)
    result = verify_fix_evidence(before, after, claimed, repo_path=path)
    assert result.status == "unverified" and not result.git_confirmed


def test_positive_control_real_git_change_is_verified(git_repo):
    """Non-vacuity: the same guard DOES return verified_git for a real before->after change."""
    repo, first, second = git_repo
    before, after = _pair("buggy", "fixed", "d1", "d2", first, second)
    assert verify_fix_evidence(before, after, second, repo_path=repo).status == "verified_git"
    same = _pair("buggy", "fixed", "d1", "d1", first, second)
    assert verify_fix_evidence(*same, second, repo_path=repo).status == "unverified"


# ---------------------------------------------------------------------------
# P-G: fixture labelling
# ---------------------------------------------------------------------------

_fixture_arg = st.sampled_from((None, True, False))
_insert_op = st.tuples(
    st.sampled_from(("generic", "trusted")),
    st.sampled_from(("positive", "provisional_negative", "authoritative_negative")),
    _fixture_arg,
)


# Feature: hauntgraph-core, Property 25: Scenario records are fixture-tagged
@prop_settings(100)
@given(
    is_fixture=st.booleans(),
    inserts=st.lists(_insert_op, min_size=1, max_size=6),
    tamper_idx=st.one_of(st.none(), st.integers(0, 10)),
)
def test_fixture_flag_is_never_silently_lost(is_fixture, inserts, tamper_idx):
    cond = make_condition(5000)
    w = build_world([cond], is_fixture=is_fixture)
    repo, xid = w.repo, w.execution_id
    verifier = repo.provenance_verifier()
    stored = []
    for i, (path, typ, explicit) in enumerate(inserts):
        before_seq = repo.committed_seq_cutoff()
        before_rows = len(repo.list_observations(xid))
        at = T0 + ms(i)
        make = trusted_observation if path == "trusted" else untrusted_observation
        if explicit is not None and explicit != is_fixture:
            with pytest.raises(FixtureClassificationError):
                make(repo, xid, cond, typ, at, is_fixture=explicit)
            # Rejected: neither a row nor a sequence number was consumed.
            assert repo.committed_seq_cutoff() == before_seq
            assert len(repo.list_observations(xid)) == before_rows
            continue
        obs = make(repo, xid, cond, typ, at, is_fixture=explicit)
        assert obs.is_fixture is is_fixture
        back = repo.get_observation(obs.id)
        assert back is not None and back.is_fixture is is_fixture
        if path == "trusted":
            assert verifier.verify(back)
            assert not verifier.verify(back.model_copy(update={"is_fixture": not is_fixture}))
            assert not verifier.verify(back.model_copy(update={"is_fixture": None}))
        else:
            assert not verifier.verify(back)  # the generic path never carries a trusted tag
        stored.append(back)

    # Exactly the accepted inserts are stored, every one with the execution's value.
    rows = repo.list_observations(xid)
    assert len(rows) == len(stored)
    assert all(o.is_fixture is is_fixture for o in rows)
    assert scenario_evidence_is_fixture(repo, xid) is is_fixture  # execution AND all rows

    # "iff": a single row relabelled behind the API (raw SQL) turns the answer False
    # for a fixture execution, and a fixture-flagged row cannot rescue a real execution.
    if tamper_idx is not None and rows:
        target = rows[tamper_idx % len(rows)]
        repo.connection.execute(
            "UPDATE observation SET is_fixture = ? WHERE id = ?", (int(not is_fixture), target.id)
        )
        assert scenario_evidence_is_fixture(repo, xid) is False
        if target.provenance_mac:
            assert not verifier.verify(repo.get_observation(target.id))
    assert scenario_evidence_is_fixture(repo, "exe_does_not_exist") is False
