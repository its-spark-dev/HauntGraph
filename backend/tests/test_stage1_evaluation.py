"""Task 6.1 — Stage-1 per-condition evaluation (engine/stage1.py).

One test per design guarantee:

* classification branches on ``Observation.observation_type`` (never Finding.kind);
* an ExecutionClaim is not even an input to Stage 1 (claims never change a result);
* a provisional_negative cannot establish VIOLATION;
* VIOLATION requires an authoritative_negative;
* checker_error → INCONCLUSIVE (never a fabricated failure);
* a missing/unobservable source does not auto-VIOLATION (PENDING open / INCONCLUSIVE expired);
* future-captured / not-yet-ingested evidence is excluded (via Task 4.2 admissibility);
* a late-captured positive (capture_ts > window_expiry) cannot satisfy;
* PENDING is preserved while the window is open and nothing decisive yet;
* INTEGRATION REGRESSION: superseding an Observation at a later ingestion boundary
  does NOT change the per-condition result computed at an earlier (evaluation_time,
  seq_cutoff), while an evaluation as-of the later boundary reflects the supersession.
"""

from __future__ import annotations

import inspect
import sqlite3
from datetime import UTC, datetime, timedelta

from hauntgraph.engine.admissibility import repository_status_as_of
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.stage1 import ConditionEvaluation, evaluate_condition
from hauntgraph.models.contract import ContractCondition, Predicate
from hauntgraph.models.evidence import ExecutionClaim, Observation
from hauntgraph.models.ids import new_contract_id, new_id
from hauntgraph.store.repository import EvidenceRepository

NOW = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(seconds=10)
LATER = NOW + timedelta(seconds=10)
# A generous as-of visibility cutoff for the synthetic (non-repo) unit tests.
CUTOFF = 1000
# Window opens at NOW's reference; expiry 5s after EARLIER (so EARLIER positives
# are in-window and NOW is still before expiry for "window open" tests).
WINDOW_EXPIRY_OPEN = NOW + timedelta(seconds=5)
WINDOW_EXPIRY_EXPIRED = NOW - timedelta(seconds=1)
EXECUTION_ID_PREFIX = "exc_"


def _condition() -> ContractCondition:
    return ContractCondition(
        id="cnd_target",
        observable_source="report_db.rows",
        predicate=Predicate(operator="exists"),
    )


def _obs(**overrides) -> Observation:
    base = dict(
        execution_id="exc_1",
        condition_id="cnd_target",
        source="independent",
        observation_type="positive",
        capture_ts=EARLIER,
        ingestion_seq=1,
        ingestion_ts=EARLIER,
        classification="Recorded_Fact",
        timestamp_trusted=True,
        status="active",
    )
    base.update(overrides)
    return Observation(**base)


# --- branches on observation_type, never Finding.kind -----------------------


def test_branches_on_observation_type_not_finding_kind() -> None:
    """The function signature/logic consumes observation_type, never a Finding.

    evaluate_condition accepts Observations only; a positive observation_type
    drives SATISFIED. (A Finding has a ``kind`` field; it is never passed here.)
    """
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="positive", capture_ts=EARLIER)],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert isinstance(result, ConditionEvaluation)
    assert result.result == "SATISFIED"
    # Structurally: the only evidence parameter is a list of Observations.
    params = inspect.signature(evaluate_condition).parameters
    assert "observations" in params
    assert "findings" not in params  # Finding.kind is never an input


def test_authoritative_negative_establishes_violation() -> None:
    """A trusted authoritative_negative with no positive → VIOLATION."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="authoritative_negative")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "VIOLATION"


# --- a claim is never an input and never changes the result -----------------


def test_execution_claim_is_not_an_input_to_stage1() -> None:
    """An ExecutionClaim cannot be passed in and never alters the result.

    The claim side is structurally excluded: evaluate_condition takes no claim
    parameter. We also prove behaviourally that the independently computed
    result (VIOLATION from an authoritative_negative) is unaffected by the mere
    existence of a 'success' claim object.
    """
    params = inspect.signature(evaluate_condition).parameters
    assert "claim" not in params and "claims" not in params

    cond = _condition()
    # A self-reported success claim exists in the system...
    _success_claim = ExecutionClaim(
        execution_id="exc_1",
        reported_status="success",
        capture_ts=EARLIER,
        ingestion_seq=1,
        ingestion_ts=EARLIER,
    )
    # ...but Stage 1 only sees the independent authoritative_negative → VIOLATION.
    result = evaluate_condition(
        cond,
        [_obs(observation_type="authoritative_negative")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "VIOLATION"


# --- provisional_negative cannot establish VIOLATION ------------------------


def test_provisional_negative_cannot_establish_violation() -> None:
    """A provisional_negative alone is not decisive: PENDING while open."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="provisional_negative")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "PENDING"
    assert result.result != "VIOLATION"


def test_provisional_negative_after_expiry_is_inconclusive_not_violation() -> None:
    """A provisional_negative after expiry → INCONCLUSIVE (never VIOLATION)."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="provisional_negative")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_EXPIRED,
    )
    assert result.result == "INCONCLUSIVE"
    assert result.result != "VIOLATION"


# --- checker_error → INCONCLUSIVE -------------------------------------------


def test_checker_error_is_inconclusive() -> None:
    """A checker_error → INCONCLUSIVE, never a fabricated failure."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="checker_error")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "INCONCLUSIVE"
    assert result.result != "VIOLATION"


# --- missing / unobservable source does not auto-VIOLATION ------------------


def test_absent_source_pending_while_open() -> None:
    """A missing/unobservable source → PENDING while the window is open."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
        references_absent_source=lambda _c: True,
    )
    assert result.result == "PENDING"
    assert result.result != "VIOLATION"


def test_absent_source_inconclusive_after_expiry() -> None:
    """A missing/unobservable source → INCONCLUSIVE after expiry (not VIOLATION)."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_EXPIRED,
        references_absent_source=lambda _c: True,
    )
    assert result.result == "INCONCLUSIVE"
    assert result.result != "VIOLATION"


def test_no_evidence_absence_is_not_failure() -> None:
    """No admissible evidence at all: PENDING open / INCONCLUSIVE expired, never VIOLATION."""
    cond = _condition()
    open_result = evaluate_condition(cond, [], NOW, CUTOFF, WINDOW_EXPIRY_OPEN)
    assert open_result.result == "PENDING"
    expired_result = evaluate_condition(cond, [], NOW, CUTOFF, WINDOW_EXPIRY_EXPIRED)
    assert expired_result.result == "INCONCLUSIVE"


# --- future-captured / not-yet-ingested excluded (Task 4.2) -----------------


def test_future_captured_evidence_excluded() -> None:
    """A future-captured positive (capture_ts > now) is excluded → PENDING."""
    cond = _condition()
    # A positive captured in the logical future relative to the evaluation.
    result = evaluate_condition(
        cond,
        [_obs(observation_type="positive", capture_ts=LATER)],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    # Not admissible → no satisfying positive → PENDING (window open).
    assert result.result == "PENDING"


def test_not_yet_ingested_evidence_excluded() -> None:
    """A not-yet-ingested positive (ingestion_seq > seq_cutoff) is excluded."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="positive", ingestion_seq=50)],
        NOW,
        5,  # cutoff below the observation's ingestion_seq
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "PENDING"  # invisible as-of the cutoff


# --- late-captured positive cannot satisfy an expired window ----------------


def test_late_captured_positive_cannot_satisfy() -> None:
    """A positive captured after window_expiry cannot satisfy the window.

    The positive is admissible (capture_ts <= now, ingested) but is dropped by
    the satisfaction horizon (capture_ts > window_expiry), so an otherwise-open
    evaluation with no other evidence stays PENDING, never SATISFIED.
    """
    cond = _condition()
    # window_expiry is BEFORE the positive's capture, but the window is still
    # open at `now` only if now < window_expiry. Use an expired window so the
    # late positive is the only candidate and it must not count.
    late_positive = _obs(
        observation_type="positive",
        capture_ts=NOW - timedelta(milliseconds=500),  # admissible (<= now)
    )
    window_expiry = NOW - timedelta(seconds=1)  # positive captured AFTER expiry
    result = evaluate_condition(cond, [late_positive], NOW, CUTOFF, window_expiry)
    assert result.result != "SATISFIED"
    assert result.result == "INCONCLUSIVE"  # expired window, nothing satisfying


# --- PENDING preserved while window open and nothing decisive ---------------


def test_pending_preserved_while_window_open() -> None:
    """Only provisional reads while the window is open → PENDING (delayed consistency)."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="provisional_negative")],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,
    )
    assert result.result == "PENDING"


def test_satisfied_is_terminal_even_with_open_window() -> None:
    """An in-window positive → SATISFIED even while the window is still open."""
    cond = _condition()
    result = evaluate_condition(
        cond,
        [_obs(observation_type="positive", capture_ts=EARLIER)],
        NOW,
        CUTOFF,
        WINDOW_EXPIRY_OPEN,  # window still open at `now`
    )
    assert result.result == "SATISFIED"


# --- INTEGRATION REGRESSION: historical as-of integrity ---------------------


def _seed_parents(conn: sqlite3.Connection) -> dict[str, str]:
    contract_id = new_contract_id()
    condition_id = "cnd_target"
    execution_id = new_id(EXECUTION_ID_PREFIX)
    ts = NOW.isoformat()
    conn.execute(
        "INSERT INTO outcome_contract (id, name, version, created_at) VALUES (?, ?, ?, ?)",
        (contract_id, "phantom-success", "1", ts),
    )
    conn.execute(
        "INSERT INTO contract_condition "
        "(id, contract_id, observable_source, predicate_json, "
        " observation_window_ms, required) VALUES (?, ?, ?, ?, ?, ?)",
        (condition_id, contract_id, "report_db.rows", '{"operator": "exists"}', 5000, 1),
    )
    conn.execute(
        "INSERT INTO execution "
        "(id, contract_id, contract_version, scenario, "
        " implementation_version_label, is_fixture) VALUES (?, ?, ?, ?, ?, ?)",
        (execution_id, contract_id, "1", "phantom_success", "buggy", 1),
    )
    conn.commit()
    return {"contract_id": contract_id, "condition_id": condition_id, "execution_id": execution_id}


def test_superseding_later_does_not_change_earlier_asof_result() -> None:
    """Superseding an Observation LATER never changes an EARLIER as-of result.

    Build a real repository, insert an admissible positive, evaluate as-of the
    cutoff C1 (SATISFIED). Supersede the positive at a later boundary C2 > C1.
    Re-evaluate as-of C1 → still SATISFIED (unchanged). Evaluate as-of C2 → the
    supersession is reflected: the positive is no longer admissible, so with an
    open window the result is PENDING (and INCONCLUSIVE after expiry).
    """
    repo = EvidenceRepository.open_memory(clock=ManualClock(start=NOW))
    ids = _seed_parents(repo.connection)
    cond = _condition()

    stored = repo.insert_observation(
        Observation(
            execution_id=ids["execution_id"],
            condition_id="cnd_target",
            source="independent",
            observation_type="positive",
            capture_ts=EARLIER,
            ingestion_seq=0,  # repository re-stamps the real seq
            ingestion_ts=EARLIER,
            classification="Recorded_Fact",
        )
    )
    c1 = repo.committed_seq_cutoff()  # as-of boundary that admits the positive
    resolver = repository_status_as_of(repo)
    reloaded = repo.get_observation(stored.id)

    window_open = NOW + timedelta(seconds=5)
    # As-of C1: the positive is admissible and in-window → SATISFIED.
    result_c1_before = evaluate_condition(
        cond, [reloaded], NOW, c1, window_open, status_as_of=resolver
    )
    assert result_c1_before.result == "SATISFIED"

    # Supersede the positive at a LATER ingestion boundary C2 > C1.
    c2 = repo.supersede_observation(stored.id, new_status="superseded")
    assert c2 > c1
    reloaded_after = repo.get_observation(stored.id)  # status column now 'superseded'

    # Re-evaluate as-of the EARLIER cutoff C1 → result is UNCHANGED (SATISFIED):
    # the supersession boundary is after C1, so as-of C1 the row is still active.
    result_c1_after = evaluate_condition(
        cond, [reloaded_after], NOW, c1, window_open, status_as_of=resolver
    )
    assert result_c1_after.result == "SATISFIED"
    assert result_c1_after.result == result_c1_before.result

    # Evaluate as-of the LATER cutoff C2 → the supersession IS reflected: the
    # positive is no longer admissible, so with an open window the result drops
    # to PENDING (no admissible satisfying positive).
    result_c2 = evaluate_condition(
        cond, [reloaded_after], NOW, c2, window_open, status_as_of=resolver
    )
    assert result_c2.result == "PENDING"
    assert result_c2.result != "SATISFIED"

    # And as-of C2 with an EXPIRED window → INCONCLUSIVE (absence, not VIOLATION).
    expired = NOW - timedelta(seconds=1)
    result_c2_expired = evaluate_condition(
        cond, [reloaded_after], NOW, c2, expired, status_as_of=resolver
    )
    assert result_c2_expired.result == "INCONCLUSIVE"
    repo.close()
