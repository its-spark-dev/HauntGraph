"""Task 6.3: the complete per-condition decision table, driven by real evidence.

Every row of design.md "Per-condition decision table" and edge cases (a)-(f)
are exercised. Wherever the :class:`IndependentChecker` can produce the case,
the observations here are the checker's ACTUAL output (a real ``RunReportDB``
file, real committed rows / deletions, an ``EvidenceRepository``, a logical
clock). Observations are hand-built (through the repository's trusted writer
capability, or the generic insert path, or ``model_copy``) ONLY where the real
checker cannot produce the case; each such test says so in its docstring.

What the real checker cannot produce: an ``authoritative_negative`` before the
deadline (it emits only ``provisional_negative`` while ``now < expiry``), two
opposing observations with the SAME binding over one committed state (one honest
checker has one answer per predicate),
an untrusted-timestamp observation, and observations with forged / missing
provenance.

Scope: Stage 1 only (``evaluate_condition``). Aggregation / claim alignment
(Task 7) is out of scope. Claims are not an input to Stage 1; the claim-only
rows are therefore evaluated with no observations.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime

import pytest
from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.binding import make_absent_source_resolver
from hauntgraph.engine.clock import AcceleratedClock, ManualClock, VirtualClock
from hauntgraph.engine.identity import (
    INDEPENDENT_CHECKER_SOURCE,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import ConditionEvaluation
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

from tests.trusted_fixtures import evaluate_trusted

WINDOW_MS = 5000
COND_ID = "cnd_target"
SOURCE = "report_db.rows"
CONTRACT_VERSION = "1"


def _cond() -> ContractCondition:
    return ContractCondition(
        id=COND_ID, observable_source=SOURCE, predicate=Predicate(operator="exists")
    )


def _equals_cond(expected: str) -> ContractCondition:
    """Same condition id as ``_cond()``, different predicate (a different proposition)."""
    return ContractCondition(
        id=COND_ID,
        observable_source=SOURCE,
        predicate=Predicate(operator="equals", expected=expected),
    )


def _seed(repo: EvidenceRepository) -> str:
    conn = repo.connection
    contract_id, execution_id = new_contract_id(), new_id("exc_")
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "c", "1", "2025-01-01T12:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO contract_condition (id, contract_id, observable_source, predicate_json, "
        "observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (COND_ID, contract_id, SOURCE, '{"operator": "exists"}', WINDOW_MS, 1),
    )
    conn.execute(
        "INSERT INTO execution (id, contract_id, contract_version, scenario, "
        "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return execution_id


@dataclass
class Env:
    db: RunReportDB
    clock: VirtualClock
    repo: EvidenceRepository
    exe: str
    checker: IndependentChecker
    start: datetime
    #: Condition under evaluation (default ``_cond()``); a builder may set another
    #: because terminal evidence only counts for the proposition it is bound to.
    eval_cond: ContractCondition | None = None

    @property
    def expiry(self) -> datetime:
        return self.clock.window_expiry(self.start, WINDOW_MS)

    # -- real-checker helpers -------------------------------------------
    def check(self, checker: IndependentChecker | None = None) -> Observation:
        return (checker or self.checker).check(
            execution_id=self.exe, window_start=self.start, window_ms=WINDOW_MS
        )

    def checker_for(self, cond: ContractCondition) -> IndependentChecker:
        return IndependentChecker(
            db=self.db,
            repo=self.repo,
            clock=self.clock,
            condition=cond,
            contract_version=CONTRACT_VERSION,
        )

    def commit_row(self) -> None:
        res = execute_persistence_attempt(
            db=self.db,
            repo=self.repo,
            execution_id=self.exe,
            attempt_number=1,
            policy=SeededFaultPolicy(enabled=False),
            clock=self.clock,
        )
        assert res.committed

    def add_row(self, content: str) -> None:
        with sqlite3.connect(self.db.path) as conn:
            conn.execute(
                "INSERT INTO report (content, created_at) VALUES (?, ?)", (content, f"t-{content}")
            )

    def drop_rows(self) -> None:
        with sqlite3.connect(self.db.path) as conn:
            conn.execute("DELETE FROM report")

    def drop_table(self) -> None:
        with sqlite3.connect(self.db.path) as conn:
            conn.execute("DROP TABLE report")

    def to_deadline(self) -> None:
        self.clock.advance(WINDOW_MS)

    # -- constructed (trusted-writer) observation -----------------------
    def trusted(
        self,
        otype: str,
        snapshot: str,
        capture_ts: datetime | None = None,
        binding: str | None = None,
    ) -> Observation:
        ts = capture_ts or self.clock.now()
        return self.repo.trusted_observation_writer().insert_checker_observation(
            Observation(
                execution_id=self.exe,
                condition_id=COND_ID,
                source=INDEPENDENT_CHECKER_SOURCE,
                observation_type=otype,
                capture_ts=ts,
                ingestion_seq=0,
                ingestion_ts=ts,
                classification="Recorded_Fact",
            ),
            source_of_truth_id=self.db.report_db_identity,
            snapshot_id=snapshot,
            condition_binding=binding or condition_binding_digest(_cond(), CONTRACT_VERSION),
        )

    def untagged(self, otype: str, **extra) -> Observation:
        """Client-style observation through the generic path (no trusted provenance)."""
        ts = self.clock.now()
        return self.repo.insert_observation(
            Observation(
                execution_id=self.exe,
                condition_id=COND_ID,
                source="client",
                observation_type=otype,
                capture_ts=ts,
                ingestion_seq=0,
                ingestion_ts=ts,
                classification="Recorded_Fact",
                **extra,
            )
        )

    # -- evaluation ------------------------------------------------------
    def evaluate(
        self,
        observations: list[Observation],
        *,
        now: datetime | None = None,
        cutoff: int | None = None,
        absent=None,
        with_status: bool = False,
    ) -> ConditionEvaluation:
        kw = {}
        if absent is not None:
            kw["references_absent_source"] = absent
        if with_status:
            kw["status_as_of"] = repository_status_as_of(self.repo)
        return evaluate_trusted(
            self.repo,
            self.eval_cond or _cond(),
            observations,
            now if now is not None else self.clock.now(),
            cutoff if cutoff is not None else self.repo.committed_seq_cutoff(),
            self.expiry,
            contract_version=CONTRACT_VERSION,
            **kw,
        )


def _make_env(clock: VirtualClock) -> Iterator[Env]:
    with RunReportDB.create() as db:
        repo = EvidenceRepository.open_memory(clock=clock)
        exe = _seed(repo)
        checker = IndependentChecker(
            db=db, repo=repo, clock=clock, condition=_cond(), contract_version=CONTRACT_VERSION
        )
        yield Env(db, clock, repo, exe, checker, clock.now())
        repo.close()


@pytest.fixture
def env() -> Iterator[Env]:
    yield from _make_env(ManualClock())


@pytest.fixture
def env_accel() -> Iterator[Env]:
    # factor=1.0: logical time == wall time + explicit advances, so the 5 s
    # window cannot lapse by itself during a fast test; deadlines are reached by
    # the arithmetic ``advance``.
    yield from _make_env(AcceleratedClock(factor=1.0))


# ===========================================================================
# Row: contains checker_error -> INCONCLUSIVE (open and expired)  [edge (c)]
# ===========================================================================


def test_row_checker_error_missing_db_file_inconclusive_open_and_expired(env: Env) -> None:
    env.db.path.unlink()  # the checker's read cannot complete
    err = env.check()
    assert err.observation_type == "checker_error"
    assert env.evaluate([err]).result == "INCONCLUSIVE"  # window open
    env.to_deadline()
    assert env.evaluate([err]).result == "INCONCLUSIVE"  # window expired


def test_row_checker_error_dropped_table_inconclusive(env: Env) -> None:
    env.drop_table()
    err = env.check()
    assert err.observation_type == "checker_error"
    assert env.evaluate([err]).result == "INCONCLUSIVE"


def test_row_checker_error_alongside_positive_never_satisfied_or_violation(env: Env) -> None:
    env.commit_row()
    p = env.check()
    env.drop_table()
    err = env.check()
    assert (p.observation_type, err.observation_type) == ("positive", "checker_error")
    r = env.evaluate([p, err])
    assert r.result == "INCONCLUSIVE"
    assert r.supporting_observation_ids == [err.id]


def test_row_checker_error_alongside_authoritative_negative_never_violation(env: Env) -> None:
    env.to_deadline()
    n = env.check()
    env.drop_table()
    err = env.check()
    assert (n.observation_type, err.observation_type) == (
        "authoritative_negative",
        "checker_error",
    )
    assert env.evaluate([n, err]).result == "INCONCLUSIVE"
    assert env.evaluate([n]).result == "VIOLATION"  # control: without the error it is VIOLATION


# ===========================================================================
# Row: same-snapshot positive + authoritative_negative -> INCONCLUSIVE [edge (b)]
# ===========================================================================


def test_row_different_predicates_same_state_real_checker_not_a_conflict(env: Env) -> None:
    """One committed state, two predicates (real checker): different bindings,
    so different propositions. NOT a conflict. Evidence counts only for the
    proposition it is bound to: evaluating ``equals alpha`` ignores the beta
    negative (SATISFIED, excluded as untrusted-for-this-condition), and
    evaluating ``equals beta`` ignores the alpha positive (VIOLATION)."""
    env.to_deadline()
    env.add_row("alpha")
    p = env.check(env.checker_for(_equals_cond("alpha")))
    n = env.check(env.checker_for(_equals_cond("beta")))
    assert (p.observation_type, n.observation_type) == ("positive", "authoritative_negative")
    assert p.snapshot_id == n.snapshot_id
    assert p.condition_binding != n.condition_binding
    env.eval_cond = _equals_cond("alpha")
    r = env.evaluate([p, n])
    assert r.conflict_finding is None
    assert r.result == "SATISFIED"
    assert r.excluded_untrusted_observation_ids == [n.id]
    env.eval_cond = _equals_cond("beta")
    r = env.evaluate([p, n])
    assert r.conflict_finding is None
    assert r.result == "VIOLATION"
    assert r.excluded_untrusted_observation_ids == [p.id]
    # Under the unrelated `exists` proposition neither counts at all.
    env.eval_cond = None
    r = env.evaluate([p, n])
    assert r.result == "INCONCLUSIVE"  # window expired, nothing bound to `exists`
    assert sorted(r.excluded_untrusted_observation_ids) == sorted([p.id, n.id])


def test_row_same_snapshot_conflict_open_window_constructed(env: Env) -> None:
    """CONSTRUCTED via the trusted writer (same condition, same binding, same
    snapshot, opposing types). A single honest checker cannot produce this: it
    models an inconsistent-checker / corrupted-evidence scenario. The real
    checker also emits no authoritative_negative while the window is open."""
    p, n = env.trusted("positive", "snap-x"), env.trusted("authoritative_negative", "snap-x")
    assert env.clock.now() < env.expiry
    r = env.evaluate([p, n])
    assert r.result == "INCONCLUSIVE" and r.conflict_finding is not None


# ===========================================================================
# Row: earlier provisional / earlier negative at another logical time, then
# in-window positive -> SATISFIED (delayed consistency)  [edges (a), (b2)]
# ===========================================================================


def test_row_provisional_then_in_window_positive_satisfied_not_conflict(env: Env) -> None:
    prov = env.check()  # absent while open
    assert prov.observation_type == "provisional_negative"
    assert env.evaluate([prov]).result == "PENDING"
    env.clock.advance(1000)
    env.commit_row()
    p = env.check()
    assert p.observation_type == "positive" and p.snapshot_id != prov.snapshot_id
    r = env.evaluate([prov, p])
    assert r.result == "SATISFIED" and r.conflict_finding is None
    env.to_deadline()  # still SATISFIED after expiry: the positive was captured in-window
    assert env.evaluate([prov, p]).result == "SATISFIED"


def test_accelerated_clock_provisional_then_positive_then_deadline_violation(
    env_accel: Env,
) -> None:
    """Same flow on AcceleratedClock (logical time moved by arithmetic advance)."""
    e = env_accel
    prov = e.check()
    assert prov.observation_type == "provisional_negative"
    e.clock.advance(1000)
    e.commit_row()
    p = e.check()
    assert e.evaluate([prov, p]).result == "SATISFIED"
    # Independent scenario on the same clock: emptied table at the deadline.
    e.drop_rows()
    e.to_deadline()
    n = e.check()
    assert n.observation_type == "authoritative_negative"
    assert e.evaluate([n]).result == "VIOLATION"


def test_row_earlier_authoritative_negative_then_in_window_positive_satisfied(env: Env) -> None:
    """Edge (b2) with a REAL authoritative negative: it can only exist at/after
    the deadline, so the in-window positive is captured at the deadline itself
    (capture_ts == expiry is in-window) over a different committed state."""
    env.to_deadline()
    n = env.check()
    env.commit_row()  # same logical instant, different committed state
    p = env.check()
    assert (n.observation_type, p.observation_type) == ("authoritative_negative", "positive")
    assert p.capture_ts == env.expiry and p.snapshot_id != n.snapshot_id
    assert not is_irreconcilable(
        p, n, _cond(), TrustedProvenanceIdentity(env.repo.provenance_verifier())
    )
    r = env.evaluate([n, p])
    assert r.result == "SATISFIED" and r.conflict_finding is None


def test_row_earlier_authoritative_negative_then_positive_open_window_constructed(
    env: Env,
) -> None:
    """CONSTRUCTED (trusted writer): an authoritative negative before the deadline
    is not something the real checker emits."""
    n = env.trusted("authoritative_negative", "snap-a")
    env.clock.advance(1000)
    p = env.trusted("positive", "snap-b")
    r = env.evaluate([n, p])
    assert r.result == "SATISFIED" and r.conflict_finding is None


# ===========================================================================
# Row: positive in window, no same-snapshot negative -> SATISFIED  [item 6]
# ===========================================================================


def test_row_positive_only_satisfied_open_and_expired(env: Env) -> None:
    env.commit_row()
    p = env.check()
    assert env.evaluate([p]).result == "SATISFIED"  # open: terminal, not PENDING
    env.to_deadline()
    assert env.evaluate([p]).result == "SATISFIED"


def test_present_then_absent_at_deadline_is_satisfied_within_window_contract(env: Env) -> None:
    """MVP contract: "the state held within the declared window".

    A positive captured in-window followed by an authoritative negative at the
    deadline, over DIFFERENT committed states, is a temporal transition, not a
    conflict, and resolves SATISFIED. A stronger "must still hold at the
    deadline" (persist-at-deadline) guarantee, where this would be VIOLATION, is
    a separately declared per-condition variant and is OUT OF SCOPE here.
    """
    env.commit_row()
    p = env.check()
    env.to_deadline()
    env.drop_rows()
    n = env.check()
    assert (p.observation_type, n.observation_type) == ("positive", "authoritative_negative")
    assert p.snapshot_id != n.snapshot_id
    r = env.evaluate([p, n])
    assert r.result == "SATISFIED" and r.conflict_finding is None


def test_absent_then_present_transition_is_not_conflict(env: Env) -> None:
    n = env.check()  # provisional absence
    env.clock.advance(500)
    env.commit_row()
    p = env.check()
    assert n.snapshot_id != p.snapshot_id
    assert env.evaluate([n, p]).result == "SATISFIED"


# ===========================================================================
# Row: late-captured positive only  [edge (e)]
# ===========================================================================


def test_row_late_captured_positive_only_expired_inconclusive(env: Env) -> None:
    env.clock.advance(WINDOW_MS + 1)
    env.commit_row()
    late = env.check()
    assert late.observation_type == "positive" and late.capture_ts > env.expiry
    assert env.evaluate([late]).result == "INCONCLUSIVE"


def test_row_late_captured_positive_open_window_not_counted_pending(env: Env) -> None:
    """Late capture / open window: a positive captured after expiry is, from an
    earlier evaluation_time inside the window, future-captured and excluded, so
    the condition is PENDING (the late one is not counted). (With a monotone
    clock the open-window cell is only reachable as an evaluation at an earlier
    logical time.)"""
    early_now = env.clock.now()
    env.clock.advance(WINDOW_MS + 1)
    env.commit_row()
    late = env.check()
    assert env.evaluate([late], now=early_now).result == "PENDING"


def test_late_positive_after_authoritative_negative_does_not_rescue_violation(env: Env) -> None:
    env.to_deadline()
    n = env.check()
    env.clock.advance(1)
    env.commit_row()
    late = env.check()
    assert late.capture_ts > env.expiry
    assert env.evaluate([n, late]).result == "VIOLATION"


# ===========================================================================
# Row: in-window positive not yet ingested  [edge (f)] + historical as-of
# ===========================================================================


def test_row_late_ingested_in_window_positive_pending_then_reassessed(env: Env) -> None:
    env.clock.advance(1000)
    old_now, old_cutoff = env.clock.now(), env.repo.committed_seq_cutoff()
    env.commit_row()
    p = env.check()  # captured in-window, ingested AFTER old_cutoff
    assert p.ingestion_seq > old_cutoff
    first = env.evaluate([p], now=old_now, cutoff=old_cutoff)
    assert first.result == "PENDING"
    later = env.evaluate([p])  # reassessment at a new cutoff counts it
    assert later.result == "SATISFIED"
    # The earlier as-of verdict is reproducible and unchanged.
    assert env.evaluate([p], now=old_now, cutoff=old_cutoff).result == first.result


def test_stale_cutoff_after_expiry_is_inconclusive_not_violation(env: Env) -> None:
    cutoff = env.repo.committed_seq_cutoff()
    env.commit_row()
    p = env.check()
    env.to_deadline()
    assert env.evaluate([p], cutoff=cutoff).result == "INCONCLUSIVE"
    assert env.evaluate([p]).result == "SATISFIED"


def test_asof_unchanged_by_later_ingestion_of_authoritative_negative(env: Env) -> None:
    env.commit_row()
    p = env.check()
    now1, cutoff1 = env.clock.now(), env.repo.committed_seq_cutoff()
    first = env.evaluate([p], now=now1, cutoff=cutoff1)
    assert first.result == "SATISFIED"
    env.to_deadline()
    env.drop_rows()
    n = env.check()
    assert env.evaluate([p, n], now=now1, cutoff=cutoff1).result == first.result


def test_asof_unchanged_by_later_supersession(env: Env) -> None:
    env.commit_row()
    p = env.check()
    now1, cutoff1 = env.clock.now(), env.repo.committed_seq_cutoff()
    assert env.evaluate([p], now=now1, cutoff=cutoff1, with_status=True).result == "SATISFIED"
    boundary = env.repo.supersede_observation(p.id, new_status="superseded")
    env.clock.advance(10)
    # committed_seq_cutoff() now covers the supersession boundary (no workaround needed)
    cutoff2 = env.repo.committed_seq_cutoff()
    assert cutoff2 >= boundary > cutoff1
    # earlier cutoff: still active as-of then
    assert env.evaluate([p], now=now1, cutoff=cutoff1, with_status=True).result == "SATISFIED"
    # later (current) cutoff: the positive is no longer active, so nothing decisive remains
    assert env.evaluate([p], cutoff=cutoff2, with_status=True).result == "PENDING"


def test_future_captured_evidence_excluded(env: Env) -> None:
    early = env.clock.now()
    env.clock.advance(1000)
    env.commit_row()
    p = env.check()
    assert env.evaluate([p], now=early).result == "PENDING"
    assert env.evaluate([p]).result == "SATISFIED"


# ===========================================================================
# Row: authoritative_negative, no valid positive -> VIOLATION
# ===========================================================================


def test_row_authoritative_negative_real_checker_violation_only_at_deadline(env: Env) -> None:
    before = env.check()  # window open
    assert before.observation_type == "provisional_negative"
    assert env.evaluate([before]).result == "PENDING"  # never VIOLATION before the deadline
    env.clock.advance(WINDOW_MS - 1)
    assert env.check().observation_type == "provisional_negative"
    env.clock.advance(1)  # now == expiry
    n = env.check()
    assert n.observation_type == "authoritative_negative"
    assert env.evaluate([n]).result == "VIOLATION"


def test_row_authoritative_negative_open_window_constructed_violation(env: Env) -> None:
    """CONSTRUCTED (trusted writer): the table says VIOLATION for an
    authoritative negative regardless of window state; the real checker only
    produces one at/after the deadline."""
    n = env.trusted("authoritative_negative", "snap-1")
    assert env.evaluate([n]).result == "VIOLATION"


# ===========================================================================
# Row: only provisional_negative; empty (claim-only); absent source
# ===========================================================================


def test_row_provisional_only_pending_then_inconclusive(env: Env) -> None:
    prov = env.check()
    assert prov.observation_type == "provisional_negative"
    assert env.evaluate([prov]).result == "PENDING"
    env.to_deadline()
    assert env.evaluate([prov]).result == "INCONCLUSIVE"  # never VIOLATION from a provisional


def test_row_claim_only_no_observations_pending_then_inconclusive(env: Env) -> None:
    """An Execution_Claim is not a Stage 1 input, so claim-only means no observations."""
    assert env.evaluate([]).result == "PENDING"
    env.to_deadline()
    assert env.evaluate([]).result == "INCONCLUSIVE"


@pytest.mark.parametrize("unavailable", [False, True])
def test_row_absent_or_unavailable_source_pending_then_inconclusive(
    env: Env, unavailable: bool
) -> None:
    if unavailable:
        resolver = make_absent_source_resolver({SOURCE}, unavailable_sources={SOURCE})
    else:
        resolver = make_absent_source_resolver(set())  # source unknown to the environment
    assert resolver(_cond())
    assert env.evaluate([], absent=resolver).result == "PENDING"
    env.to_deadline()
    r = env.evaluate([], absent=resolver)
    assert r.result == "INCONCLUSIVE"


def test_absent_source_never_violation_even_with_authoritative_negative(env: Env) -> None:
    env.to_deadline()
    n = env.check()
    assert n.observation_type == "authoritative_negative"
    resolver = make_absent_source_resolver(set())
    assert env.evaluate([n], absent=resolver).result == "INCONCLUSIVE"


def test_failed_observation_source_is_not_a_verified_negative(env: Env) -> None:
    env.db.path.unlink()
    env.to_deadline()
    err = env.check()
    assert err.observation_type == "checker_error"
    assert env.evaluate([err]).result != "VIOLATION"


# ===========================================================================
# Untrusted timestamp; provenance vs VIOLATION  [item 9]
# ===========================================================================


def test_untrusted_timestamp_observation_is_excluded(env: Env) -> None:
    """CONSTRUCTED (model_copy): the real checker never emits untrusted timestamps."""
    env.commit_row()
    p = env.check()
    untrusted = p.model_copy(update={"timestamp_trusted": False})
    assert env.evaluate([untrusted]).result == "PENDING"
    env.to_deadline()
    assert env.evaluate([untrusted]).result == "INCONCLUSIVE"
    n_untrusted = env.untagged("authoritative_negative", timestamp_trusted=False)
    assert env.evaluate([n_untrusted]).result == "INCONCLUSIVE"  # cannot create VIOLATION


def test_forged_provenance_cannot_create_conflict_or_outcome(env: Env) -> None:
    """CONSTRUCTED via the generic path (which discards client provenance).

    An untagged positive and untagged authoritative_negative carrying matching
    client-chosen snapshot ids have identity None, so no conflict is created,
    and (Preflight 1) neither is trusted terminal evidence: no SATISFIED, no
    VIOLATION. Both are preserved and reported as excluded.
    """
    kw = {"producer_id": INDEPENDENT_CHECKER_SOURCE, "source_of_truth_id": "x", "snapshot_id": "s"}
    p = env.untagged("positive", **kw)
    n = env.untagged("authoritative_negative", **kw)
    assert p.snapshot_id is None and n.snapshot_id is None  # tag discarded at insert
    r = env.evaluate([p, n])
    assert r.result == "PENDING" and r.conflict_finding is None
    assert sorted(r.excluded_untrusted_observation_ids) == sorted([p.id, n.id])
    env.to_deadline()
    assert env.evaluate([p, n]).result == "INCONCLUSIVE"


def test_tampered_tag_cannot_suppress_a_genuine_conflict_into_violation(env: Env) -> None:
    """A same-binding, same-snapshot conflict (CONSTRUCTED via the trusted writer;
    a real checker cannot produce one) whose negative loses its valid tag is no
    longer detected as a conflict. Observed result: SATISFIED (the in-window
    positive decides); it never becomes VIOLATION because positives are checked
    before authoritative negatives."""
    env.to_deadline()
    p, n = env.trusted("positive", "snap-t"), env.trusted("authoritative_negative", "snap-t")
    assert env.evaluate([p, n]).result == "INCONCLUSIVE"  # same binding+snapshot: conflict
    n_tampered = n.model_copy(update={"provenance_mac": "0" * 64})
    r = env.evaluate([p, n_tampered])
    assert r.result == "SATISFIED" and r.conflict_finding is None


def test_untagged_authoritative_negative_should_not_establish_violation(env: Env) -> None:
    """A client-built authoritative_negative (generic path, no trusted tag) is not
    trusted terminal evidence, so it cannot establish VIOLATION (Preflight 1)."""
    n = env.untagged("authoritative_negative")
    assert n.producer_id is None and n.provenance_mac is None
    r = env.evaluate([n])
    assert r.result != "VIOLATION"
    assert r.result == "PENDING"  # window open: same as no evidence
    assert r.excluded_untrusted_observation_ids == [n.id]


# ===========================================================================
# Machine-checked decision table: (observation set x window state) -> result
# ===========================================================================
# Each builder returns (observations, eval_now, cutoff, absent) with None for
# "default". ``state`` is "open" or "expired"; builders for real-checker-only
# cases that need the deadline are only listed for "expired".

Built = tuple[list[Observation], datetime | None, int | None, object]


def _b_error(e: Env, state: str) -> Built:
    e.drop_table()
    if state == "expired":
        e.to_deadline()
    return [e.check()], None, None, None


def _b_error_plus_positive(e: Env, state: str) -> Built:
    e.commit_row()
    p = e.check()
    e.drop_table()
    if state == "expired":
        e.to_deadline()
    return [p, e.check()], None, None, None


def _b_different_predicates_real(e: Env, state: str) -> Built:
    e.eval_cond = _equals_cond("alpha")  # evidence counts only for its own proposition
    e.to_deadline()
    e.add_row("alpha")
    return (
        [
            e.check(e.checker_for(_equals_cond("alpha"))),
            e.check(e.checker_for(_equals_cond("beta"))),
        ],
        None,
        None,
        None,
    )


def _b_conflict_constructed(e: Env, state: str) -> Built:
    obs = [e.trusted("positive", "s"), e.trusted("authoritative_negative", "s")]
    if state == "expired":
        e.to_deadline()
    return obs, None, None, None


def _b_prov_then_positive(e: Env, state: str) -> Built:
    prov = e.check()
    e.clock.advance(1000)
    e.commit_row()
    p = e.check()
    if state == "expired":
        e.to_deadline()
    return [prov, p], None, None, None


def _b_neg_then_positive(e: Env, state: str) -> Built:
    n = e.trusted("authoritative_negative", "a")
    e.clock.advance(1000)
    p = e.trusted("positive", "b")
    if state == "expired":
        e.to_deadline()
    return [n, p], None, None, None


def _b_positive(e: Env, state: str) -> Built:
    e.commit_row()
    p = e.check()
    if state == "expired":
        e.to_deadline()
    return [p], None, None, None


def _b_late_positive(e: Env, state: str) -> Built:
    early = e.clock.now()
    e.clock.advance(WINDOW_MS + 1)
    e.commit_row()
    late = e.check()
    return [late], (early if state == "open" else None), None, None


def _b_late_ingested(e: Env, state: str) -> Built:
    e.clock.advance(1000)
    now0, cutoff0 = e.clock.now(), e.repo.committed_seq_cutoff()
    e.commit_row()
    p = e.check()
    if state == "expired":
        e.to_deadline()
        return [p], None, cutoff0, None
    return [p], now0, cutoff0, None


def _b_auth_negative(e: Env, state: str) -> Built:
    if state == "open":
        return [e.trusted("authoritative_negative", "s")], None, None, None
    e.to_deadline()
    return [e.check()], None, None, None


def _b_prov_only(e: Env, state: str) -> Built:
    prov = e.check()
    if state == "expired":
        e.to_deadline()
    return [prov], None, None, None


def _b_empty(e: Env, state: str) -> Built:
    if state == "expired":
        e.to_deadline()
    return [], None, None, None


def _b_absent_source(e: Env, state: str) -> Built:
    if state == "expired":
        e.to_deadline()
    return [], None, None, make_absent_source_resolver(set())


TABLE: list[tuple[str, Callable[[Env, str], Built], str, str]] = [
    ("checker_error", _b_error, "open", "INCONCLUSIVE"),
    ("checker_error", _b_error, "expired", "INCONCLUSIVE"),
    ("error+positive", _b_error_plus_positive, "open", "INCONCLUSIVE"),
    ("error+positive", _b_error_plus_positive, "expired", "INCONCLUSIVE"),
    ("different_predicates_same_state", _b_different_predicates_real, "expired", "SATISFIED"),
    ("same_snapshot_conflict_built", _b_conflict_constructed, "open", "INCONCLUSIVE"),
    ("same_snapshot_conflict_built", _b_conflict_constructed, "expired", "INCONCLUSIVE"),
    ("provisional_then_positive", _b_prov_then_positive, "open", "SATISFIED"),
    ("provisional_then_positive", _b_prov_then_positive, "expired", "SATISFIED"),
    ("negative_then_positive_other_snapshot", _b_neg_then_positive, "open", "SATISFIED"),
    ("negative_then_positive_other_snapshot", _b_neg_then_positive, "expired", "SATISFIED"),
    ("positive_only", _b_positive, "open", "SATISFIED"),
    ("positive_only", _b_positive, "expired", "SATISFIED"),
    ("late_captured_positive", _b_late_positive, "open", "PENDING"),
    ("late_captured_positive", _b_late_positive, "expired", "INCONCLUSIVE"),
    ("late_ingested_positive", _b_late_ingested, "open", "PENDING"),
    ("late_ingested_positive", _b_late_ingested, "expired", "INCONCLUSIVE"),
    ("authoritative_negative", _b_auth_negative, "open", "VIOLATION"),
    ("authoritative_negative", _b_auth_negative, "expired", "VIOLATION"),
    ("provisional_only", _b_prov_only, "open", "PENDING"),
    ("provisional_only", _b_prov_only, "expired", "INCONCLUSIVE"),
    ("empty_claim_only", _b_empty, "open", "PENDING"),
    ("empty_claim_only", _b_empty, "expired", "INCONCLUSIVE"),
    ("absent_source", _b_absent_source, "open", "PENDING"),
    ("absent_source", _b_absent_source, "expired", "INCONCLUSIVE"),
]


@pytest.mark.parametrize(
    ("builder", "state", "expected"),
    [pytest.param(b, s, x, id=f"{name}-{s}") for name, b, s, x in TABLE],
)
def test_decision_table_matrix(env: Env, builder, state: str, expected: str) -> None:
    obs, now, cutoff, absent = builder(env, state)
    if state == "open" and now is None:
        assert env.clock.now() < env.expiry  # the "open" cell really is open
    if state == "expired":
        assert env.clock.now() >= env.expiry
    r = env.evaluate(obs, now=now, cutoff=cutoff, absent=absent)
    assert r.result == expected
    if expected != "INCONCLUSIVE" or "conflict" not in builder.__name__:
        assert r.conflict_finding is None
    else:
        assert r.conflict_finding is not None
