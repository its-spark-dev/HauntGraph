"""Task 11.1 property tests: claim/evidence trust boundaries (P-A, P-B, P-C).

Invariants covered (all on real in-memory SQLite state, ManualClock):

* P-A  Claim independence at the boundary: any set/order of ExecutionClaims leaves
  the per-condition results, aggregate verdict and persisted verdict row identical
  to the no-claims baseline; only the derived alignment varies and it is
  NOT_ASSESSABLE unless the verdict is VERIFIED/VIOLATION with exactly one
  terminal claim status.
* P-B  Forged / untrusted terminal evidence never changes a terminal result and,
  alone, never yields SATISFIED/VIOLATION (aggregate never VERIFIED/VIOLATION);
  forged rows stay stored and are listed as excluded.
* P-C  Historical as-of stability: a result recorded at (evaluation_time,
  seq_cutoff) is reproduced after any later ingestion/supersession; evidence
  ingested after the cutoff is invisible at it; committed_seq_cutoff() only grows.

Existing tests already cover the pure aggregation matrix, the alignment
permutation property and single-example forged-evidence cases; these properties
exercise the orchestration/persistence boundary on top of them.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from hauntgraph.engine.aggregation import aggregate
from hauntgraph.engine.alignment import select_latest_alignment
from hauntgraph.engine.identity import INDEPENDENT_CHECKER_SOURCE, condition_binding_digest
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_observation_id
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hypothesis import given
from hypothesis import strategies as st

from tests.hypothesis_strategies import (
    T0,
    aggregate_oracle,
    alignment_oracle,
    build_world,
    claims_st,
    contract_spec_st,
    expected_result,
    insert_claims,
    make_condition,
    ms,
    prop_settings,
    stage1_at,
    table_rows,
    write_scenario,
)
from tests.trusted_fixtures import (
    CONTRACT_VERSION,
    trusted_observation,
    untrusted_observation,
)

# ---------------------------------------------------------------------------
# P-A
# ---------------------------------------------------------------------------


def _verdict_core(world, execution_id: str) -> list[tuple]:
    """Verdict rows minus ids/recorded_at (ids are per-world ULIDs)."""
    rows = world.repo.connection.execute(
        "SELECT verdict, per_condition_json, evaluation_time, seq_cutoff FROM outcome_verdict "
        "WHERE execution_id = ? ORDER BY rowid",
        (execution_id,),
    ).fetchall()
    return [tuple(r) for r in rows]


# Feature: hauntgraph-core, Property 5: Outcome_Verdict is independent of claim evidence
# Feature: hauntgraph-core, Property 17: Claim_Alignment is the table mapping
@prop_settings(100)
@given(spec=contract_spec_st(), claims=claims_st, seed=st.integers(0, 2**31))
def test_claims_never_change_verdict_only_alignment(spec, claims, seed):
    conds, scenarios, offset = spec
    now = T0 + ms(offset)

    def world_with(claim_list):
        w = build_world(conds)
        for c, s in zip(conds, scenarios, strict=True):
            write_scenario(w, c, s, offset)
        cutoff = w.repo.committed_seq_cutoff()  # evidence-only boundary, same in every world
        insert_claims(w, claim_list)
        return w, cutoff

    base, cutoff = world_with([])
    with_claims, cutoff2 = world_with(claims)
    shuffled = list(claims)
    random.Random(seed).shuffle(shuffled)
    reordered, _ = world_with(shuffled)
    assert cutoff == cutoff2

    out0 = evaluate_and_persist(
        base.repo, base.clock, base.execution_id, evaluation_time=now, seq_cutoff=cutoff
    )
    outs = [
        evaluate_and_persist(
            w.repo, w.clock, w.execution_id, evaluation_time=now, seq_cutoff=cutoff
        )
        for w in (with_claims, reordered)
    ]

    statuses = [s for s, _ in claims]
    for out in outs:
        # Verdict side: byte-identical to the no-claims baseline.
        assert out.verdict == out0.verdict
        assert out.per_condition == out0.per_condition
        assert out.seq_cutoff == out0.seq_cutoff
    assert _verdict_core(with_claims, with_claims.execution_id) == _verdict_core(
        base, base.execution_id
    )
    assert _verdict_core(reordered, reordered.execution_id) == _verdict_core(
        base, base.execution_id
    )
    # Verdict equals the independent oracle over the scenario-derived results.
    expected_pc = {
        c.id: expected_result(s.kind, c.observation_window_ms, offset)
        for c, s in zip(conds, scenarios, strict=True)
    }
    assert out0.per_condition == expected_pc
    assert out0.verdict == aggregate_oracle(conds, expected_pc)

    # Alignment side: the only thing claims may influence.
    assert out0.alignment == "NOT_ASSESSABLE"
    for w, out in zip((with_claims, reordered), outs, strict=True):
        want = alignment_oracle(out.verdict, statuses)
        assert out.alignment == want
        latest = select_latest_alignment(w.repo.list_alignments(w.execution_id))
        assert latest is not None and latest.alignment == want
        if want != "NOT_ASSESSABLE":
            assert out.verdict in ("VERIFIED", "VIOLATION")
            assert len({s for s in statuses if s in ("success", "failure")}) == 1
        conflicting = {"success", "failure"} <= set(statuses)
        kinds = [f.kind for f in w.repo.list_findings(w.execution_id)]
        assert (kinds.count("conflicting_claims") == 1) == conflicting
        assert kinds.count("conflicting_claims") <= 1
        # Claims add no finding other than conflicting_claims.
        base_kinds = Counter(f.kind for f in base.repo.list_findings(base.execution_id))
        assert Counter(k for k in kinds if k != "conflicting_claims") == base_kinds
    assert outs[0].alignment == outs[1].alignment  # insertion order is irrelevant

    # Re-evaluating at the LATER committed cutoff (after claims advanced the counter)
    # still gives the same verdict/per-condition result.
    later = evaluate_and_persist(
        with_claims.repo, with_claims.clock, with_claims.execution_id, evaluation_time=now
    )
    assert later.seq_cutoff >= cutoff
    assert (later.verdict, later.per_condition) == (out0.verdict, out0.per_condition)


# ---------------------------------------------------------------------------
# P-B
# ---------------------------------------------------------------------------

TYPES = ("positive", "provisional_negative", "authoritative_negative", "checker_error")
TERMINAL = ("positive", "authoritative_negative")

_source_st = st.one_of(
    st.sampled_from([INDEPENDENT_CHECKER_SOURCE, "agent", "claim", "checker", "independent"]),
    st.text(min_size=1, max_size=10),
)
_hex64 = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)


@dataclass(frozen=True)
class Forged:
    path: str  # generic (stored) | fabricated (hand-built) | tampered (copy of genuine)
    obs_type: str
    source: str
    producer: str | None
    sot: str | None
    snap: str | None
    binding_kind: str  # right (the genuine digest for the cond) | random | none
    binding_hex: str
    mac: str | None
    is_fixture: bool | None
    capture_off: int
    ts_trusted: bool
    cond_idx: int
    seq_frac: int
    tamper: str
    base_idx: int


def _forged_st(types):
    return st.builds(
        Forged,
        path=st.sampled_from(("generic", "fabricated", "tampered")),
        obs_type=st.sampled_from(types),
        source=_source_st,
        producer=st.one_of(
            st.none(), st.sampled_from([INDEPENDENT_CHECKER_SOURCE, "agent"]), st.text(max_size=8)
        ),
        sot=st.one_of(st.none(), st.just("sot-fixture"), st.text(max_size=8)),
        snap=st.one_of(st.none(), st.just("snap-1"), st.text(max_size=8)),
        binding_kind=st.sampled_from(("right", "random", "none")),
        binding_hex=_hex64,
        mac=st.one_of(st.none(), st.just("0" * 64), _hex64, st.just("")),
        is_fixture=st.sampled_from((None, True)),  # False is rejected at insert (see P-G)
        capture_off=st.integers(0, 9000),
        ts_trusted=st.sampled_from((True, True, True, False)),
        cond_idx=st.integers(0, 1),
        seq_frac=st.integers(0, 100),
        tamper=st.sampled_from(("id", "type", "capture_ts", "fixture", "binding", "producer")),
        base_idx=st.integers(0, 50),
    )


def _build_forged(world, f: Forged, conds, genuine: list[Observation], cutoff: int):
    """Return ``(observation, stored)`` for one forgery recipe."""
    cond = conds[f.cond_idx % len(conds)]
    ts = T0 + ms(f.capture_off)
    if f.binding_kind == "right":
        binding = condition_binding_digest(cond, CONTRACT_VERSION)
    elif f.binding_kind == "random":
        binding = f.binding_hex
    else:
        binding = None
    tags = dict(
        producer_id=f.producer,
        source_of_truth_id=f.sot,
        snapshot_id=f.snap,
        condition_binding=binding,
        provenance_mac=f.mac or None,
    )
    if f.path == "generic":
        obs = untrusted_observation(
            world.repo,
            world.execution_id,
            cond,
            f.obs_type,
            ts,
            source=f.source,
            timestamp_trusted=f.ts_trusted,
            is_fixture=f.is_fixture,
            **tags,
        )
        return obs, True
    # Tamper only genuine TERMINAL rows: a copy of a genuine checker_error is itself a
    # legitimate (provenance-free) checker_error, which may rightly move a result.
    bases = [g for g in genuine if g.observation_type in TERMINAL]
    if f.path == "tampered" and bases:
        g = bases[f.base_idx % len(bases)]
        # Always a fresh id (the MAC covers the id, so even an unchanged copy fails).
        update: dict = {"id": new_observation_id()}
        if f.tamper == "type":
            update["observation_type"] = next(t for t in TYPES[:3] if t != g.observation_type)
        elif f.tamper == "capture_ts":
            update["capture_ts"] = g.capture_ts + ms(1 + f.capture_off % 50)
        elif f.tamper == "fixture":
            update["is_fixture"] = not g.is_fixture
        elif f.tamper == "binding":
            update["condition_binding"] = f.binding_hex
        elif f.tamper == "producer":
            update["producer_id"] = f.producer or "agent"
        return g.model_copy(update=update), False
    obs = Observation(
        execution_id=world.execution_id,
        condition_id=cond.id,
        source=f.source,
        observation_type=f.obs_type,
        capture_ts=ts,
        ingestion_seq=cutoff * f.seq_frac // 100,
        ingestion_ts=ts,
        classification="Recorded_Fact",
        is_fixture=f.is_fixture,
        timestamp_trusted=f.ts_trusted,
        **tags,
    )
    return obs, False


def _admissible_for(o: Observation, cond, now: datetime, cutoff: int) -> bool:
    return (
        o.condition_id == cond.id
        and o.capture_ts <= now
        and o.ingestion_seq <= cutoff
        and o.timestamp_trusted
    )


# Feature: hauntgraph-core, Property 7: VIOLATION requires a trustworthy contradiction
# Feature: hauntgraph-core, Property 6: A success claim alone never yields VERIFIED
@prop_settings(100)
@given(
    spec=contract_spec_st(max_conditions=2),
    forged=st.lists(
        _forged_st(("positive", "provisional_negative", "authoritative_negative")), max_size=6
    ),
    data=st.data(),
)
def test_forged_terminal_evidence_never_changes_genuine_result(spec, forged, data):
    conds, scenarios, offset = spec
    now = T0 + ms(offset)
    w = build_world(conds)
    genuine: list[Observation] = []
    for c, s in zip(conds, scenarios, strict=True):
        genuine += write_scenario(w, c, s, offset)
    genuine_ids = {o.id for o in genuine}
    seq_range = w.repo.committed_seq_cutoff()

    built = [_build_forged(w, f, conds, genuine, seq_range) for f in forged]
    cutoff = w.repo.committed_seq_cutoff()  # includes the generic-stored forgeries
    forged_obs = [o for o, _ in built]
    stored_forged = [o for o, stored in built if stored]
    forged_ids = {o.id for o in forged_obs}
    assert not forged_ids & genuine_ids
    mixed = data.draw(
        st.permutations(
            w.repo.list_observations(w.execution_id) + [o for o, stored in built if not stored]
        )
    )

    for c in conds:
        base = stage1_at(w, c, genuine, now, cutoff)
        got = stage1_at(w, c, mixed, now, cutoff)
        # Terminal/provisional forgeries cannot move the per-condition result.
        assert got.result == base.result
        assert set(got.supporting_observation_ids) == set(base.supporting_observation_ids)
        assert not (set(got.supporting_observation_ids) & forged_ids)
        # Every admissible forged terminal observation is listed as excluded, and
        # nothing genuine is.
        want_excluded = {
            o.id
            for o in forged_obs
            if o.observation_type in TERMINAL and _admissible_for(o, c, now, cutoff)
        }
        assert set(got.excluded_untrusted_observation_ids) == want_excluded

    # Persisted path: only generic-stored forgeries are visible to the store.
    out = evaluate_and_persist(
        w.repo, w.clock, w.execution_id, evaluation_time=now, seq_cutoff=cutoff
    )
    expected_pc = {c.id: stage1_at(w, c, genuine, now, cutoff).result for c in conds}
    assert out.per_condition == expected_pc
    assert out.verdict == aggregate_oracle(conds, expected_pc)
    stored_ids = {o.id for o in w.repo.list_observations(w.execution_id)}
    assert {o.id for o in stored_forged} <= stored_ids  # retained, never deleted
    findings = w.repo.list_findings(w.execution_id)
    for c in conds:
        stored_excl = {
            o.id
            for o in stored_forged
            if o.observation_type in TERMINAL and _admissible_for(o, c, now, cutoff)
        }
        if stored_excl:
            notes = [
                f.note
                for f in findings
                if f.kind == "evidence_gap" and f.condition_id == c.id and f.observation_ids == []
            ]
            assert any(all(i in n for i in stored_excl) for n in notes)


# Feature: hauntgraph-core, Property 4: Absent or unobservable sources are Unknown, never satisfied
# Feature: hauntgraph-core, Property 15: Untrusted-timestamp Observations are excluded and recorded
@prop_settings(100)
@given(
    spec=contract_spec_st(max_conditions=2),
    forged=st.lists(_forged_st(TYPES), max_size=6),
)
def test_only_forged_evidence_never_verifies_or_violates(spec, forged):
    conds, _scenarios, offset = spec
    now = T0 + ms(offset)
    w = build_world(conds)
    cutoff = 10
    built = [_build_forged(w, f, conds, [], cutoff) for f in forged]
    all_obs = [o for o, _ in built]
    stored = [o for o, s in built if s]

    def oracle(observations, c):
        has_error = any(
            o.observation_type == "checker_error" and _admissible_for(o, c, now, 10**9)
            for o in observations
        )
        if has_error:
            return "INCONCLUSIVE"
        return "PENDING" if offset < c.observation_window_ms else "INCONCLUSIVE"

    evals = []
    for c in conds:
        ev = stage1_at(w, c, all_obs, now, 10**9)
        assert ev.result == oracle(all_obs, c)
        assert ev.result not in ("SATISFIED", "VIOLATION")
        evals.append(ev)
    assert aggregate(conds, evals).verdict not in ("VERIFIED", "VIOLATION")

    out = evaluate_and_persist(w.repo, w.clock, w.execution_id, evaluation_time=now)
    assert out.per_condition == {c.id: oracle(stored, c) for c in conds}
    assert out.verdict in ("PENDING", "INCONCLUSIVE")
    assert {o.id for o in stored} <= {o.id for o in w.repo.list_observations(w.execution_id)}


# ---------------------------------------------------------------------------
# P-C
# ---------------------------------------------------------------------------

_ingest_op = st.tuples(
    st.just("ingest"),
    st.sampled_from(TYPES),
    st.integers(0, 8000),
    st.sampled_from(("s1", "s2", "s3")),
)
_supersede_op = st.tuples(st.just("supersede"), st.integers(0, 50))
ops_st = st.lists(st.one_of(_ingest_op, _supersede_op), min_size=1, max_size=10)


# Feature: hauntgraph-core, Property 14: Observation_Window boundary and as-of visibility
@prop_settings(100)
@given(
    window=st.sampled_from((1000, 2000, 3000, 5000)),
    offset=st.integers(0, 7000),
    ops=ops_st,
    split=st.integers(0, 10),
)
def test_asof_result_is_stable_under_later_ingestion_and_supersession(window, offset, ops, split):
    cond = make_condition(window)
    w = build_world([cond])
    repo, xid = w.repo, w.execution_id
    now = T0 + ms(offset)
    ingested: list[Observation] = []
    superseded: set[str] = set()
    last_cutoff = repo.committed_seq_cutoff()
    pinned = None  # (cutoff, per_condition, verdict, stage1 result, verdict_rows, finding_rows)

    def pin():
        cutoff = repo.committed_seq_cutoff()
        out = evaluate_and_persist(repo, w.clock, xid, evaluation_time=now, seq_cutoff=cutoff)
        ev = stage1_at(w, cond, repo.list_observations(xid), now, cutoff)
        assert ev.result == out.per_condition[cond.id]
        return (
            cutoff,
            out,
            table_rows(repo, "outcome_verdict", xid),
            table_rows(repo, "verification_finding", xid),
        )

    for i, op in enumerate(ops):
        if i == split:
            pinned = pin()
        if op[0] == "ingest":
            _, typ, off, snap = op
            if typ == "checker_error":
                o = untrusted_observation(repo, xid, cond, typ, T0 + ms(off))
            else:
                o = trusted_observation(repo, xid, cond, typ, T0 + ms(off), snapshot_id=snap)
            ingested.append(o)
        else:
            live = [o for o in ingested if o.id not in superseded]
            if not live:
                continue
            target = live[op[1] % len(live)]
            repo.supersede_observation(target.id)
            superseded.add(target.id)
        cutoff_now = repo.committed_seq_cutoff()
        assert cutoff_now > last_cutoff  # non-decreasing (every successful op advances it)
        last_cutoff = cutoff_now
    if pinned is None:
        pinned = pin()

    cutoff, out, verdict_rows, finding_rows = pinned
    again = evaluate_and_persist(repo, w.clock, xid, evaluation_time=now, seq_cutoff=cutoff)
    assert (again.verdict, again.per_condition) == (out.verdict, out.per_condition)
    assert not again.new_verdict_row and again.new_finding_ids == []
    assert table_rows(repo, "outcome_verdict", xid) == verdict_rows
    assert table_rows(repo, "verification_finding", xid) == finding_rows

    # Evidence ingested after the cutoff is invisible at it.
    everything = repo.list_observations(xid)
    visible = [o for o in everything if o.ingestion_seq <= cutoff]
    full = stage1_at(w, cond, everything, now, cutoff)
    restricted = stage1_at(w, cond, visible, now, cutoff)
    assert (full.result, full.supporting_observation_ids) == (
        restricted.result,
        restricted.supporting_observation_ids,
    )
    assert full.result == out.per_condition[cond.id]
    # A later cutoff may differ, but must never retroactively edit the recorded row.
    latest = evaluate_and_persist(repo, w.clock, xid, evaluation_time=now)
    assert latest.seq_cutoff >= cutoff
    assert table_rows(repo, "outcome_verdict", xid)[: len(verdict_rows)] == verdict_rows
