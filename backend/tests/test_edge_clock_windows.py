"""Task 11.2: Virtual_Clock edges at observation-window boundaries, through the real
independent checker, a real isolated report DB, Stage 1, aggregation and persistence.

Complements ``test_virtual_clock.py`` (pure clock arithmetic) and the property tests
(Stage-1 boundary +-1 in memory): here the boundary is crossed by real checker reads and
the outcome is the PERSISTED verdict and alignment, under both clock backings.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import timedelta

import pytest
from hauntgraph.engine.clock import AcceleratedClock, ManualClock, VirtualClock
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.orchestration.evaluation import evaluate_and_persist

from tests.edge_support import (
    T0,
    WINDOW_MS,
    claim,
    make_file_world,
    no_leaks,  # noqa: F401  (fixture)
    open_repo,
    run_threads,
)

pytestmark = pytest.mark.usefixtures("no_leaks")


def _clock(kind: str) -> VirtualClock:
    if kind == "manual":
        return ManualClock(start=T0)
    # factor ~0: logical time moves ONLY by explicit advance(), so an exact-boundary
    # capture cannot drift by wall-clock microseconds. (The accelerated coupling term
    # itself is covered by test_virtual_clock.py.)
    return AcceleratedClock(factor=1e-9, start=T0)


@dataclass(frozen=True)
class Outcome:
    verdict: str
    per_condition: tuple[str, ...]
    alignment: str
    observation_types: tuple[str, ...]


def _run(tmp_path, clock_kind: str, *, row: bool, offset_ms: int) -> Outcome:
    """One scenario: advance to ``expiry + offset_ms``, optionally commit a row, read, evaluate."""
    w = make_file_world(
        tmp_path, filename=f"{clock_kind}-{row}-{offset_ms}-{uuid.uuid4().hex[:6]}.sqlite3"
    )
    clock = _clock(clock_kind)
    with RunReportDB.create() as db:
        repo = open_repo(w.path, clock)
        try:
            checker = IndependentChecker(
                db=db, repo=repo, clock=clock, condition=w.condition, contract_version="1"
            )
            repo.insert_claim(claim(w.execution_id, "success"))
            clock.advance(WINDOW_MS + offset_ms)
            if row:
                res = execute_persistence_attempt(
                    db=db,
                    repo=repo,
                    execution_id=w.execution_id,
                    attempt_number=1,
                    policy=SeededFaultPolicy(enabled=False),
                    clock=clock,
                )
                assert res.committed
            obs = checker.check(execution_id=w.execution_id, window_start=T0, window_ms=WINDOW_MS)
            if row:  # the capture instant is exactly where the scenario says it is
                assert obs.capture_ts == T0 + timedelta(milliseconds=WINDOW_MS + offset_ms)
            out = evaluate_and_persist(repo, clock, w.execution_id)
            return Outcome(
                out.verdict,
                tuple(out.per_condition.values()),
                out.current_alignment or "",
                tuple(o.observation_type for o in repo.list_observations(w.execution_id)),
            )
        finally:
            repo.close()


@pytest.mark.parametrize("clock_kind", ["manual", "accelerated"])
@pytest.mark.parametrize(
    ("offset_ms", "verdict", "alignment"),
    [(-1, "VERIFIED", "MATCH"), (0, "VERIFIED", "MATCH"), (1, "INCONCLUSIVE", "NOT_ASSESSABLE")],
    ids=["1ms-before-expiry", "exactly-at-expiry", "1ms-after-expiry"],
)
def test_positive_captured_at_expiry_counts_one_ms_later_does_not(
    tmp_path, clock_kind, offset_ms, verdict, alignment
) -> None:
    """Window rule: a committed positive captured at or before expiry satisfies the
    condition; captured one logical millisecond after expiry it does not (and the success
    claim then cannot be matched)."""
    got = _run(tmp_path, clock_kind, row=True, offset_ms=offset_ms)
    assert (got.verdict, got.alignment) == (verdict, alignment)
    assert got.observation_types == ("positive",)


def test_accelerated_and_manual_clock_produce_identical_outcomes(tmp_path) -> None:
    """Same scenario, two clock backings: identical outcome-level results (verdict,
    per-condition results, alignment, observation types) for the boundary cells, an
    authoritative absence at the deadline, and a provisional absence 1 ms before it."""
    scenarios = [
        dict(row=True, offset_ms=-1),
        dict(row=True, offset_ms=0),
        dict(row=True, offset_ms=1),
        dict(row=False, offset_ms=0),
        dict(row=False, offset_ms=-1),
    ]
    for sc in scenarios:
        manual = _run(tmp_path, "manual", **sc)
        accelerated = _run(tmp_path, "accelerated", **sc)
        assert manual == accelerated, (sc, manual, accelerated)
    at_deadline = _run(tmp_path, "manual", row=False, offset_ms=0)
    assert at_deadline == Outcome(
        "VIOLATION", ("VIOLATION",), "OVERCLAIM", ("authoritative_negative",)
    )
    before_deadline = _run(tmp_path, "manual", row=False, offset_ms=-1)
    assert (before_deadline.verdict, before_deadline.observation_types) == (
        "PENDING",
        ("provisional_negative",),
    )


def test_accelerated_clock_never_goes_backwards_under_concurrent_now() -> None:
    """Many threads reading one accelerated clock each see non-decreasing logical time,
    and the clock afterwards is not behind anything any thread observed."""
    clock = AcceleratedClock(factor=1000.0, start=T0)
    threads, reads = 8, 2000

    def worker(_i: int, start: threading.Barrier):
        start.wait()
        return [clock.now() for _ in range(reads)]

    results, errors = run_threads([worker] * threads)
    assert errors == []
    for series in results:
        assert len(series) == reads
        assert all(a <= b for a, b in zip(series, series[1:], strict=False))
    assert clock.now() >= max(series[-1] for series in results)
    assert min(series[0] for series in results) >= T0
