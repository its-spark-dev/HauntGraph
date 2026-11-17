"""Task 7.1: Stage 2 aggregation precedence VIOLATION > INCONCLUSIVE > PENDING > VERIFIED.

Three layers:

* table-driven / Hypothesis tests of the pure ``aggregate`` against an
  independent max-by-precedence oracle (hand-built ``ConditionEvaluation`` is
  just data here; aggregation trusts Stage 1 output by contract);
* integration tests that feed ``aggregate`` the output of the REAL Stage 1 over
  REAL ``IndependentChecker`` observations (real ``RunReportDB``,
  ``EvidenceRepository``, ``ManualClock``). Only the same-snapshot conflict
  condition is built through the repository's trusted writer ("controlled"),
  because one honest checker has one answer per committed state;
* forged-evidence tests proving untrusted observations cannot create a terminal
  aggregate result.
"""

from __future__ import annotations

import ast
import importlib.util
import inspect
import itertools
from datetime import UTC, datetime, timedelta

import hauntgraph.engine.aggregation as aggregation_module
import pytest
from hauntgraph.engine import aggregate as aggregate_exported
from hauntgraph.engine.aggregation import AggregationInputError, aggregate
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.stage1 import ConditionEvaluation
from hauntgraph.faultlab import (
    IndependentChecker,
    RunReportDB,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import ExecutionClaim
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.trusted_fixtures import (
    CONTRACT_VERSION,
    evaluate_trusted,
    trusted_observation,
    untrusted_observation,
)

RESULTS = ["SATISFIED", "VIOLATION", "PENDING", "INCONCLUSIVE"]
#: Independent oracle: higher rank wins. A required SATISFIED-only set is VERIFIED.
RANK = {"VIOLATION": 3, "INCONCLUSIVE": 2, "PENDING": 1, "SATISFIED": 0}
RANK_TO_VERDICT = {3: "VIOLATION", 2: "INCONCLUSIVE", 1: "PENDING", 0: "VERIFIED"}


def oracle(pairs: list[tuple[bool, str]]) -> str:
    """Expected verdict for ``[(required, result), ...]``."""
    required = [r for req, r in pairs if req]
    if not required:
        return "INCONCLUSIVE"
    return RANK_TO_VERDICT[max(RANK[r] for r in required)]


def _cond(cid: str, required: bool = True) -> ContractCondition:
    return ContractCondition(
        id=cid,
        observable_source="report_db.rows",
        predicate=Predicate(operator="exists"),
        required=required,
    )


def _ev(cid: str, result: str) -> ConditionEvaluation:
    return ConditionEvaluation(condition_id=cid, result=result)  # type: ignore[arg-type]


def _build(pairs: list[tuple[bool, str]]):
    conds = [_cond(f"cnd_{i}", req) for i, (req, _) in enumerate(pairs)]
    evs = [_ev(f"cnd_{i}", res) for i, (_, res) in enumerate(pairs)]
    return conds, evs


def _agg(pairs: list[tuple[bool, str]]):
    conds, evs = _build(pairs)
    return aggregate(conds, evs)


# ===========================================================================
# (a) precedence: worked examples, exhaustive table, Hypothesis property
# ===========================================================================
@pytest.mark.parametrize(
    ("results", "expected"),
    [
        (["VIOLATION", "INCONCLUSIVE"], "VIOLATION"),
        (["INCONCLUSIVE", "PENDING"], "INCONCLUSIVE"),
        (["PENDING", "SATISFIED", "SATISFIED"], "PENDING"),
        (["SATISFIED", "SATISFIED", "SATISFIED"], "VERIFIED"),  # window still open: satisfied
        # same-snapshot intra-condition conflict (INCONCLUSIVE) + separate VIOLATION
        (["INCONCLUSIVE", "VIOLATION", "SATISFIED"], "VIOLATION"),
        (["VIOLATION", "PENDING", "SATISFIED"], "VIOLATION"),
    ],
)
def test_aggregation_precedence_worked_examples(results, expected) -> None:
    assert _agg([(True, r) for r in results]).verdict == expected


@pytest.mark.parametrize(
    "results",
    [combo for n in (2, 3) for combo in itertools.product(RESULTS, repeat=n)],
)
def test_aggregation_precedence(results) -> None:
    """Every combination of the four results over 2-3 required conditions."""
    pairs = [(True, r) for r in results]
    res = _agg(pairs)
    assert res.verdict == oracle(pairs)
    assert dict(res.per_condition) == {f"cnd_{i}": r for i, r in enumerate(results)}


@settings(max_examples=200, deadline=None)
@given(pairs=st.lists(st.tuples(st.booleans(), st.sampled_from(RESULTS)), min_size=1, max_size=8))
def test_aggregation_matches_oracle_for_random_mixes(pairs) -> None:
    assert _agg(pairs).verdict == oracle(pairs)


@settings(max_examples=200, deadline=None)
@given(
    required=st.lists(st.sampled_from(RESULTS), min_size=1, max_size=5),
    optional=st.lists(st.sampled_from(RESULTS), max_size=5),
)
def test_adding_optional_conditions_never_changes_verdict(required, optional) -> None:
    base = [(True, r) for r in required]
    extended = base + [(False, r) for r in optional]
    assert _agg(extended).verdict == _agg(base).verdict == oracle(base)


# ===========================================================================
# (d) optional conditions
# ===========================================================================
@pytest.mark.parametrize("optional_result", RESULTS)
def test_optional_condition_never_changes_verified(optional_result) -> None:
    res = _agg([(True, "SATISFIED"), (False, optional_result)])
    assert res.verdict == "VERIFIED"
    assert res.per_condition["cnd_1"] == optional_result  # still reported


@pytest.mark.parametrize("required_result", ["VIOLATION", "INCONCLUSIVE", "PENDING"])
def test_optional_satisfied_never_rescues_required(required_result) -> None:
    res = _agg([(True, required_result), (False, "SATISFIED")])
    assert res.verdict == RANK_TO_VERDICT[RANK[required_result]]


def test_no_required_conditions_fails_closed_to_inconclusive() -> None:
    """Product-owner decision: an all-optional contract is never a vacuous VERIFIED."""
    for r in RESULTS:
        res = _agg([(False, r)])
        assert res.verdict == "INCONCLUSIVE"
        assert res.per_condition == {"cnd_0": r}


# ===========================================================================
# (e) input integrity
# ===========================================================================
def test_empty_conditions_is_an_error() -> None:
    with pytest.raises(AggregationInputError, match="at least one condition"):
        aggregate([], [])


def test_missing_required_evaluation_is_an_error() -> None:
    conds = [_cond("cnd_a"), _cond("cnd_b")]
    with pytest.raises(AggregationInputError, match="missing evaluation.*cnd_b"):
        aggregate(conds, [_ev("cnd_a", "SATISFIED")])
    with pytest.raises(AggregationInputError, match="missing evaluation"):
        aggregate(conds, [])


def test_duplicate_evaluation_is_an_error() -> None:
    with pytest.raises(AggregationInputError, match="duplicate evaluation.*cnd_a"):
        aggregate([_cond("cnd_a")], [_ev("cnd_a", "SATISFIED"), _ev("cnd_a", "VIOLATION")])
    with pytest.raises(AggregationInputError, match="duplicate evaluation.*cnd_o"):
        aggregate(
            [_cond("cnd_a"), _cond("cnd_o", required=False)],
            [_ev("cnd_a", "SATISFIED"), _ev("cnd_o", "PENDING"), _ev("cnd_o", "PENDING")],
        )


def test_unknown_condition_evaluation_is_an_error() -> None:
    with pytest.raises(AggregationInputError, match="unknown condition id.*cnd_zzz"):
        aggregate([_cond("cnd_a")], [_ev("cnd_a", "SATISFIED"), _ev("cnd_zzz", "VIOLATION")])


def test_duplicate_condition_id_is_an_error() -> None:
    with pytest.raises(AggregationInputError, match="duplicate condition id"):
        aggregate([_cond("cnd_a"), _cond("cnd_a")], [_ev("cnd_a", "SATISFIED")])


def test_missing_optional_evaluation_is_allowed_and_not_reported() -> None:
    res = aggregate([_cond("cnd_a"), _cond("cnd_o", required=False)], [_ev("cnd_a", "SATISFIED")])
    assert res.verdict == "VERIFIED"
    assert dict(res.per_condition) == {"cnd_a": "SATISFIED"}


def test_evaluation_order_does_not_matter() -> None:
    conds = [_cond("cnd_a"), _cond("cnd_b")]
    evs = [_ev("cnd_a", "PENDING"), _ev("cnd_b", "VIOLATION")]
    assert aggregate(conds, evs).verdict == aggregate(conds, evs[::-1]).verdict == "VIOLATION"


def test_package_exports_aggregate() -> None:
    assert aggregate_exported is aggregate


def test_module_and_function_names_are_unambiguous() -> None:
    assert inspect.ismodule(aggregation_module)
    assert callable(aggregation_module.aggregate)
    assert callable(aggregate_exported) and not inspect.ismodule(aggregate_exported)
    assert importlib.util.find_spec("hauntgraph.engine.aggregate") is None


# ===========================================================================
# (f) claim independence
# ===========================================================================
def test_aggregate_has_no_claim_parameter() -> None:
    params = inspect.signature(aggregate).parameters
    assert list(params) == ["conditions", "evaluations"]
    assert not any("claim" in name.lower() for name in params)
    with pytest.raises(TypeError):
        aggregate([_cond("cnd_a")], [_ev("cnd_a", "SATISFIED")], claim="failure")  # type: ignore[call-arg]


def test_aggregate_module_imports_no_claim_types() -> None:
    tree = ast.parse(inspect.getsource(aggregation_module))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom | ast.Import)
        for alias in node.names
    } | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert not any("claim" in name.lower() for name in imported if name)


# ===========================================================================
# (b) integration: REAL checker output -> REAL Stage 1 -> aggregate
# ===========================================================================
WINDOW_MS = 5000
CUTOFF = 10_000
START = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

#: Condition builders: distinct ids over one real report DB.
C_ROWS = ContractCondition(
    id="cnd_rows", observable_source="report_db.rows", predicate=Predicate(operator="exists")
)
C_NEVER = ContractCondition(
    id="cnd_never",
    observable_source="report_db.rows",
    predicate=Predicate(operator="equals", expected="never-written"),
)
#: ``not_exists`` is unsupported by the checker, so it emits a real checker_error.
C_ERR = ContractCondition(
    id="cnd_err", observable_source="report_db.rows", predicate=Predicate(operator="not_exists")
)
C_CONFLICT = ContractCondition(
    id="cnd_conflict",
    observable_source="report_db.rows",
    predicate=Predicate(operator="equals", expected="conflicted"),
)


class Lab:
    """One real report DB + repository + logical clock for a multi-condition contract."""

    def __init__(self, conditions: list[ContractCondition]) -> None:
        self.conditions = conditions
        self.clock = ManualClock(start=START)
        self.db = RunReportDB.create()
        self.repo = EvidenceRepository.open_memory(clock=self.clock)
        self.start = self.clock.now()
        conn = self.repo.connection
        contract_id, self.exe = new_contract_id(), new_id("exc_")
        conn.execute(
            "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
            (contract_id, "c", CONTRACT_VERSION, "2025-01-01T12:00:00+00:00"),
        )
        for c in conditions:
            conn.execute(
                "INSERT INTO contract_condition (id, contract_id, observable_source, "
                "predicate_json, observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    c.id,
                    contract_id,
                    c.observable_source,
                    c.predicate.model_dump_json(),
                    WINDOW_MS,
                    int(c.required),
                ),
            )
        conn.execute(
            "INSERT INTO execution (id, contract_id, contract_version, scenario, "
            "implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
            (self.exe, contract_id, CONTRACT_VERSION, "phantom_success", "buggy", 1),
        )
        conn.commit()

    def close(self) -> None:
        self.repo.close()
        self.db.teardown()

    @property
    def expiry(self) -> datetime:
        return self.clock.window_expiry(self.start, WINDOW_MS)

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

    def to_deadline(self) -> None:
        self.clock.advance(WINDOW_MS)

    def real_evaluation(self, cond: ContractCondition) -> ConditionEvaluation:
        """Real checker read -> real Stage 1 for ``cond`` at the current logical time."""
        checker = IndependentChecker(
            db=self.db,
            repo=self.repo,
            clock=self.clock,
            condition=cond,
            contract_version=CONTRACT_VERSION,
        )
        obs = checker.check(execution_id=self.exe, window_start=self.start, window_ms=WINDOW_MS)
        return self.stage1(cond, [obs])

    def stage1(self, cond: ContractCondition, observations) -> ConditionEvaluation:
        return evaluate_trusted(
            self.repo, cond, observations, self.clock.now(), CUTOFF, self.expiry
        )

    def aggregate(self, evaluations: list[ConditionEvaluation]):
        return aggregate(self.conditions, evaluations)


@pytest.fixture
def make_lab():
    labs: list[Lab] = []

    def _make(conditions):
        lab = Lab(conditions)
        labs.append(lab)
        return lab

    yield _make
    for lab in labs:
        lab.close()


def test_integration_satisfied_plus_violation_at_deadline_is_violation(make_lab) -> None:
    lab = make_lab([C_ROWS, C_NEVER])
    lab.commit_row()
    lab.to_deadline()
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(C_NEVER)]
    assert [e.result for e in evs] == ["SATISFIED", "VIOLATION"]
    res = lab.aggregate(evs)
    assert res.verdict == "VIOLATION"
    assert dict(res.per_condition) == {"cnd_rows": "SATISFIED", "cnd_never": "VIOLATION"}


def test_integration_satisfied_plus_pending_in_open_window_is_pending(make_lab) -> None:
    lab = make_lab([C_ROWS, C_NEVER])
    lab.commit_row()
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(C_NEVER)]
    assert [e.result for e in evs] == ["SATISFIED", "PENDING"]
    assert lab.aggregate(evs).verdict == "PENDING"


def test_integration_all_satisfied_with_open_window_is_verified(make_lab) -> None:
    lab = make_lab([C_ROWS, second_rows := _equals("cnd_rows2", "report")])
    lab.commit_row()
    assert lab.clock.now() < lab.expiry  # window still open
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(second_rows)]
    assert [e.result for e in evs] == ["SATISFIED", "SATISFIED"]
    assert lab.aggregate(evs).verdict == "VERIFIED"


def _equals(cid: str, expected: str) -> ContractCondition:
    return ContractCondition(
        id=cid,
        observable_source="report_db.rows",
        predicate=Predicate(operator="equals", expected=expected),
    )


def _controlled_conflict_evaluation(lab: Lab) -> ConditionEvaluation:
    """CONTROLLED: a same-snapshot positive + authoritative_negative via the trusted writer.

    The honest checker cannot emit both for one committed state, so this one
    condition is built through the repository's trusted-writer capability.
    """
    ts = lab.clock.now()
    obs = [
        trusted_observation(
            lab.repo,
            lab.exe,
            C_CONFLICT,
            otype,
            ts,
            snapshot_id="snap-same",
            source_of_truth_id=lab.db.report_db_identity,
        )
        for otype in ("positive", "authoritative_negative")
    ]
    return lab.stage1(C_CONFLICT, obs)


def test_integration_same_snapshot_conflict_plus_violation_is_violation(make_lab) -> None:
    lab = make_lab([C_CONFLICT, C_NEVER])
    lab.to_deadline()
    conflict = _controlled_conflict_evaluation(lab)
    assert conflict.result == "INCONCLUSIVE" and conflict.conflict_finding is not None
    violation = lab.real_evaluation(C_NEVER)
    assert violation.result == "VIOLATION"
    res = lab.aggregate([conflict, violation])
    assert res.verdict == "VIOLATION"
    assert res.conflict_findings == (conflict.conflict_finding,)  # surfaced, not persisted


def test_integration_conflict_alone_is_inconclusive_with_finding(make_lab) -> None:
    lab = make_lab([C_CONFLICT, C_ROWS])
    lab.commit_row()
    conflict = _controlled_conflict_evaluation(lab)
    res = lab.aggregate([conflict, lab.real_evaluation(C_ROWS)])
    assert res.verdict == "INCONCLUSIVE"
    assert [f.kind for f in res.conflict_findings] == ["conflict"]


def test_integration_checker_error_plus_satisfied_is_inconclusive(make_lab) -> None:
    lab = make_lab([C_ROWS, C_ERR])
    lab.commit_row()
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(C_ERR)]
    assert [e.result for e in evs] == ["SATISFIED", "INCONCLUSIVE"]
    assert lab.aggregate(evs).verdict == "INCONCLUSIVE"


def test_integration_optional_violation_does_not_change_real_verified(make_lab) -> None:
    optional_never = C_NEVER.model_copy(update={"required": False})
    lab = make_lab([C_ROWS, optional_never])
    lab.commit_row()
    lab.to_deadline()
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(optional_never)]
    assert [e.result for e in evs] == ["SATISFIED", "VIOLATION"]
    res = lab.aggregate(evs)
    assert res.verdict == "VERIFIED"
    assert res.per_condition["cnd_never"] == "VIOLATION"


def test_integration_claims_never_change_the_verdict(make_lab) -> None:
    lab = make_lab([C_ROWS, C_NEVER])
    lab.commit_row()
    lab.to_deadline()
    evs = [lab.real_evaluation(C_ROWS), lab.real_evaluation(C_NEVER)]
    verdicts = {lab.aggregate(evs).verdict}
    for status in ("success", "failure"):
        lab.repo.insert_claim(
            ExecutionClaim(
                execution_id=lab.exe,
                reported_status=status,
                capture_ts=lab.clock.now(),
                ingestion_seq=0,
                ingestion_ts=lab.clock.now(),
            )
        )
        verdicts.add(lab.aggregate(evs).verdict)
    assert verdicts == {"VIOLATION"}


# ===========================================================================
# (c) forged evidence cannot indirectly create a terminal aggregate result
# ===========================================================================
EARLIER = START - timedelta(seconds=10)


@pytest.mark.parametrize("expired", [False, True])
def test_forged_positive_cannot_make_aggregate_verified(make_lab, expired) -> None:
    lab = make_lab([C_ROWS, C_NEVER])
    lab.commit_row()
    if expired:
        lab.to_deadline()
    forged = untrusted_observation(lab.repo, lab.exe, C_NEVER, "positive", EARLIER)
    forged_ev = lab.stage1(C_NEVER, [forged])
    assert forged_ev.excluded_untrusted_observation_ids == [forged.id]
    res = lab.aggregate([lab.real_evaluation(C_ROWS), forged_ev])
    assert res.verdict != "VERIFIED"
    assert res.verdict == ("INCONCLUSIVE" if expired else "PENDING")
    assert res.untrusted_evidence_findings == (forged_ev.untrusted_evidence_finding,)


@pytest.mark.parametrize("expired", [False, True])
def test_forged_negative_cannot_make_aggregate_violation(make_lab, expired) -> None:
    lab = make_lab([C_ROWS, C_NEVER])
    lab.commit_row()
    if expired:
        lab.to_deadline()
    forged = untrusted_observation(lab.repo, lab.exe, C_NEVER, "authoritative_negative", EARLIER)
    forged_ev = lab.stage1(C_NEVER, [forged])
    res = lab.aggregate([lab.real_evaluation(C_ROWS), forged_ev])
    assert res.verdict != "VIOLATION"
    assert res.verdict == ("INCONCLUSIVE" if expired else "PENDING")
    assert res.untrusted_evidence_findings == (forged_ev.untrusted_evidence_finding,)


def test_forged_positive_on_sole_required_condition_is_not_verified(make_lab) -> None:
    lab = make_lab([C_ROWS])  # nothing was ever committed to the report DB
    forged = untrusted_observation(lab.repo, lab.exe, C_ROWS, "positive", EARLIER)
    res = lab.aggregate([lab.stage1(C_ROWS, [forged])])
    assert res.verdict == "PENDING"
