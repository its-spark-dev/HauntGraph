"""Shared Hypothesis strategies and real-SQLite world builders (Task 11.1).

Used only by the ``test_properties_*.py`` files. Nothing here weakens the
production trust checks: genuine evidence is written ONLY through
``repo.trusted_observation_writer()`` (via ``tests.trusted_fixtures``), and
forged evidence goes through the generic insert path or is built by hand.

Determinism: every property uses :func:`prop_settings`, which sets
``derandomize=True`` so repeated runs explore the same examples (a failing
example is then reproducible on every run), and ``deadline=None`` because each
example builds a real SQLite repository.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.enums import PerConditionResult
from hauntgraph.models.evidence import ExecutionClaim, Observation
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import settings
from hypothesis import strategies as st

from tests.trusted_fixtures import (
    CONTRACT_VERSION,
    evaluate_trusted,
    trusted_observation,
    untrusted_observation,
)

T0 = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
WINDOWS_MS = (1000, 2000, 3000, 5000)

#: Evidence scenario kinds a single condition can be given (genuine evidence).
SCENARIO_KINDS = (
    "none",
    "provisional",
    "positive",
    "negative",
    "checker_error",
    "conflict",  # positive + authoritative_negative on the SAME snapshot
    "transition",  # negative at snapshot s1, positive at snapshot s2
)

#: Documented precedence used by every aggregation oracle in these tests.
PRECEDENCE = ("VIOLATION", "INCONCLUSIVE", "PENDING", "VERIFIED")
_PER_TO_VERDICT = {
    "VIOLATION": "VIOLATION",
    "INCONCLUSIVE": "INCONCLUSIVE",
    "PENDING": "PENDING",
    "SATISFIED": "VERIFIED",
}


def pbt_explore_enabled() -> bool:
    """True only when ``HAUNTGRAPH_PBT_EXPLORE=1`` (the opt-in exploration workflow)."""
    return os.environ.get("HAUNTGRAPH_PBT_EXPLORE") == "1"


def prop_settings(max_examples: int = 100) -> settings:
    """Project-wide Hypothesis settings for the property suite.

    Default (and ordinary CI): ``derandomize=True``, reproducible on every run.
    Exploration mode (``HAUNTGRAPH_PBT_EXPLORE=1``): ``derandomize=False`` so each run
    draws new examples; ``HAUNTGRAPH_PBT_EXAMPLES=N`` then overrides ``max_examples``.
    Neither variable has any effect on the default behaviour.
    """
    if pbt_explore_enabled():
        raw = os.environ.get("HAUNTGRAPH_PBT_EXAMPLES", "").strip()
        examples = int(raw) if raw else max_examples
        return settings(max_examples=examples, deadline=None, derandomize=False)
    return settings(max_examples=max_examples, deadline=None, derandomize=True)


def ms(n: int) -> timedelta:
    return timedelta(milliseconds=n)


def make_condition(window_ms: int, required: bool = True) -> ContractCondition:
    return ContractCondition(
        observable_source="report",
        predicate=Predicate(operator="exists"),
        observation_window_ms=window_ms,
        required=required,
    )


@dataclass
class World:
    """One real in-memory Evidence_Store with a persisted contract + execution."""

    repo: EvidenceRepository
    clock: ManualClock
    contract: OutcomeContract
    execution_id: str
    is_fixture: bool

    @property
    def conditions(self) -> list[ContractCondition]:
        return self.contract.conditions


def build_world(
    conditions: list[ContractCondition], *, is_fixture: bool = True, version: str = CONTRACT_VERSION
) -> World:
    """Fresh repository + validated/persisted contract + one execution at T0.

    The SAME ``ContractCondition`` objects (hence the same condition ids) may be
    reused across several worlds, so per-condition results are comparable.
    """
    clock = ManualClock(start=T0)
    repo = EvidenceRepository.open_memory(clock=clock)
    contract = OutcomeContract(name="prop", version=version, conditions=conditions)
    persist_contract(repo.connection, contract, clock=clock)
    xid = repo.insert_execution(contract.id, version, "prop", "impl", is_fixture, start_ts=T0)
    return World(repo, clock, contract, xid, is_fixture)


@dataclass(frozen=True)
class Scenario:
    """Genuine-evidence recipe for one condition."""

    kind: str
    capture_off_ms: int


def expected_result(kind: str, window_ms: int, eval_offset_ms: int) -> PerConditionResult:
    """Independent oracle for the Stage-1 result of a scenario at ``T0 + offset``."""
    window_open = eval_offset_ms < window_ms
    if kind in ("none", "provisional"):
        return "PENDING" if window_open else "INCONCLUSIVE"
    if kind in ("positive", "transition"):
        return "SATISFIED"
    if kind == "negative":
        return "VIOLATION"
    return "INCONCLUSIVE"  # checker_error, conflict


def write_scenario(
    world: World, cond: ContractCondition, scenario: Scenario, eval_offset_ms: int
) -> list[Observation]:
    """Write genuine evidence for ``cond``; every capture is <= the evaluation time.

    Positives are captured at/before the condition's window expiry. ``checker_error``
    goes through the generic path (the real checker does the same: an error read
    observed no state, so it carries no snapshot identity).
    """
    repo, xid = world.repo, world.execution_id
    off = min(scenario.capture_off_ms, eval_offset_ms)
    pos_off = min(off, cond.observation_window_ms)

    def trusted(kind: str, at: int, snap: str) -> Observation:
        return trusted_observation(repo, xid, cond, kind, T0 + ms(at), snapshot_id=snap)

    k = scenario.kind
    if k == "none":
        return []
    if k == "provisional":
        return [trusted("provisional_negative", off, "snap-prov")]
    if k == "positive":
        return [trusted("positive", pos_off, "snap-pos")]
    if k == "negative":
        return [trusted("authoritative_negative", off, "snap-neg")]
    if k == "checker_error":
        return [untrusted_observation(repo, xid, cond, "checker_error", T0 + ms(off))]
    if k == "conflict":
        return [
            trusted("positive", pos_off, "snap-same"),
            trusted("authoritative_negative", off, "snap-same"),
        ]
    if k == "transition":
        return [
            trusted("authoritative_negative", off, "snap-before"),
            trusted("positive", pos_off, "snap-after"),
        ]
    raise AssertionError(f"unknown scenario kind {k!r}")


def aggregate_oracle(
    conditions: list[ContractCondition], per_condition: dict[str, PerConditionResult]
) -> str:
    """Max-by-precedence over REQUIRED conditions only (independent of production code)."""
    required = [per_condition[c.id] for c in conditions if c.required]
    if not required:
        return "INCONCLUSIVE"
    mapped = [_PER_TO_VERDICT[r] for r in required]
    return min(mapped, key=PRECEDENCE.index)


def alignment_oracle(verdict: str, statuses: list[str]) -> str:
    """Independent restatement of the design's alignment table."""
    terminal = {s for s in statuses if s in ("success", "failure")}
    if len(terminal) != 1 or verdict not in ("VERIFIED", "VIOLATION"):
        return "NOT_ASSESSABLE"
    (reported,) = terminal
    if reported == "success":
        return "MATCH" if verdict == "VERIFIED" else "OVERCLAIM"
    return "MATCH" if verdict == "VIOLATION" else "UNDERCLAIM"


def insert_claims(world: World, claims: list[tuple[str, int]]) -> list[ExecutionClaim]:
    out = []
    for status, off in claims:
        out.append(
            world.repo.insert_claim(
                ExecutionClaim(
                    execution_id=world.execution_id,
                    reported_status=status,  # type: ignore[arg-type]
                    capture_ts=T0 + ms(off),
                    ingestion_seq=0,
                    ingestion_ts=T0,
                )
            )
        )
    return out


def table_rows(repo: EvidenceRepository, table: str, execution_id: str) -> list[tuple]:
    """Raw rows of ``table`` for one execution in insertion order (byte-comparable)."""
    cur = repo.connection.execute(
        f"SELECT * FROM {table} WHERE execution_id = ? ORDER BY rowid",  # noqa: S608
        (execution_id,),
    )
    return [tuple(r) for r in cur.fetchall()]


def status_as_of_for(repo):
    """Repository as-of status for stored rows; hand-built (unstored) rows keep their own."""
    stored = repository_status_as_of(repo)

    def resolve(obs, cutoff):
        return stored(obs, cutoff) if repo.get_observation(obs.id) is not None else obs.status

    return resolve


def stage1_at(world, cond, observations, now, cutoff):
    return evaluate_trusted(
        world.repo,
        cond,
        observations,
        now,
        cutoff,
        T0 + ms(cond.observation_window_ms),
        status_as_of=status_as_of_for(world.repo),
    )


# -- strategies --------------------------------------------------------------

scenario_st = st.builds(
    Scenario, st.sampled_from(SCENARIO_KINDS), st.integers(min_value=0, max_value=8000)
)
claim_status_st = st.sampled_from(("success", "failure", "unknown", "non_terminal"))
claims_st = st.lists(st.tuples(claim_status_st, st.integers(0, 6000)), max_size=6)


@st.composite
def contract_spec_st(draw, *, min_conditions=1, max_conditions=3, force_required=True):
    """(conditions, scenarios, eval_offset_ms) with boundary-heavy evaluation times."""
    n = draw(st.integers(min_conditions, max_conditions))
    windows = [draw(st.sampled_from(WINDOWS_MS)) for _ in range(n)]
    required = [draw(st.booleans()) for _ in range(n)]
    if force_required and not any(required):
        required[draw(st.integers(0, n - 1))] = True
    boundary = [max(0, w + d) for w in windows for d in (-1, 0, 1)]
    offset = draw(st.one_of(st.integers(0, 7000), st.sampled_from(boundary)))
    conds = [make_condition(w, r) for w, r in zip(windows, required, strict=True)]
    scenarios = [draw(scenario_st) for _ in range(n)]
    return conds, scenarios, offset


# -- random operation sequences over one execution ----------------------------

TABLES = ("outcome_verdict", "claim_alignment", "verification_finding")
EVAL_OFFSETS = (0, 500, 1000, 2000, 3000, 6000)
OBS_TYPES = ("positive", "provisional_negative", "authoritative_negative", "checker_error")

ingest_op = st.tuples(
    st.just("ingest"),
    st.sampled_from(OBS_TYPES),
    st.integers(0, 8000),
    st.sampled_from(("s1", "s2")),
)
claim_op = st.tuples(st.just("claim"), claim_status_st)
supersede_op = st.tuples(st.just("supersede"), st.integers(0, 50))
tick_op = st.tuples(st.just("tick"), st.integers(0, 3000))
eval_op = st.tuples(
    st.just("eval"),
    st.sampled_from(EVAL_OFFSETS),
    st.one_of(st.none(), st.integers(0, 50)),  # None -> current cutoff; n -> an earlier one
)
history_ops_st = st.lists(
    st.one_of(ingest_op, claim_op, supersede_op, tick_op, eval_op), max_size=14
)


class EvalRun:
    """One execution being driven through a random operation sequence."""

    def __init__(self, window: int) -> None:
        self.cond = make_condition(window)
        self.w = build_world([self.cond])
        self.repo, self.xid = self.w.repo, self.w.execution_id
        self.observations: list = []
        self.superseded: set[str] = set()
        self.cutoffs: list[int] = [self.repo.committed_seq_cutoff()]
        self.evaluations: list[tuple[datetime, int]] = []

    def rows(self) -> dict[str, list[tuple]]:
        return {t: table_rows(self.repo, t, self.xid) for t in TABLES}

    def apply_state_op(self, op) -> None:
        kind = op[0]
        if kind == "ingest":
            _, typ, off, snap = op
            at = T0 + ms(off)
            if typ == "checker_error":
                o = untrusted_observation(self.repo, self.xid, self.cond, typ, at)
            else:
                o = trusted_observation(self.repo, self.xid, self.cond, typ, at, snapshot_id=snap)
            self.observations.append(o)
        elif kind == "claim":
            insert_claims(self.w, [(op[1], 0)])
        elif kind == "supersede":
            live = [o for o in self.observations if o.id not in self.superseded]
            if live:
                target = live[op[1] % len(live)]
                self.repo.supersede_observation(target.id)
                self.superseded.add(target.id)
        elif kind == "tick":
            self.w.clock.advance(op[1])
        before = self.cutoffs[-1]
        now = self.repo.committed_seq_cutoff()
        assert now >= before  # committed_seq_cutoff() is non-decreasing
        self.cutoffs.append(now)

    def evaluate(self, off: int, cutoff: int):
        out = evaluate_and_persist(
            self.repo, self.w.clock, self.xid, evaluation_time=T0 + ms(off), seq_cutoff=cutoff
        )
        self.evaluations.append((T0 + ms(off), cutoff))
        return out

    def pick_cutoff(self, which) -> int:
        return self.cutoffs[-1] if which is None else self.cutoffs[which % len(self.cutoffs)]
