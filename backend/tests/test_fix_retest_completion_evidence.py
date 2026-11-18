"""Retest completion evidence (R8.4/R8.6): can evaluation time be mistaken for completion?

Scenario runs record a genuine ``execution.end_ts`` at run completion (Task 13.4). The retest
gate requires it: an execution without ``end_ts`` is incomplete and is never VERIFIED, and
the verdict's ``evaluation_time`` is never a substitute. These tests build real stored
records (execution row, cloned manifest, trusted checker observations, verdict history rows
through the append-only writer) and read the outcome from the real ``POST /fix-retest``
response. ``_retest`` completes the execution at its start unless ``end_off`` says otherwise
(``None`` leaves it incomplete).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from hauntgraph.engine.history import VerdictHistoryWriter
from hauntgraph.models.evidence import Observation

from tests.api_support import make_client, open_repo, run

T0 = 0  # offsets below are seconds relative to the execution start_ts
AT_START = object()  # default ``end_off``: the run completed at its own start


@pytest.fixture
def env(tmp_path):
    db = tmp_path / "evidence.sqlite3"
    client = make_client(db)
    before = run(client, "buggy")["execution_id"]
    base = run(client, "corrected")["execution_id"]
    return client, db, before, base


def _retest(
    db,
    base: str,
    *,
    start_off: int = 0,
    end_off: int | None | object = AT_START,
    observations: tuple[tuple[int, bool], ...] = ((1, True),),
    verdicts: tuple[tuple[str, int], ...] = (("VERIFIED", 5),),
) -> str:
    """Create a retest execution from real stored records, cloning ``base``'s manifest.

    ``observations`` is ``(capture_offset_s, timestamp_trusted)``; ``verdicts`` is
    ``(verdict, evaluation_offset_s)`` appended in order, each with the seq_cutoff of the
    store at append time. Offsets are relative to the base execution's start_ts.
    """
    repo = open_repo(db)
    try:
        row = repo.get_execution(base)
        manifest = repo.get_manifest(base)
        assert row is not None and row.start_ts is not None and manifest is not None
        t = row.start_ts

        def at(off: int) -> datetime:
            return t + timedelta(seconds=off)

        end = start_off if end_off is AT_START else end_off
        exe = repo.insert_execution(
            row.contract_id,
            row.contract_version,
            row.scenario,
            row.implementation_version_label,
            row.is_fixture,
            at(start_off),
            end_ts=at(end) if end is not None else None,  # type: ignore[arg-type]
        )
        repo.insert_manifest(
            manifest.model_copy(
                update={
                    "id": "mft_" + exe[4:],
                    "execution_id": exe,
                    "report_db_identity": "retest-" + exe,
                }
            )
        )
        writer = repo.trusted_observation_writer()
        for off, trusted in observations:
            writer.insert_checker_observation(
                Observation(
                    execution_id=exe,
                    source="x",
                    observation_type="positive",
                    capture_ts=at(off),
                    ingestion_seq=0,
                    ingestion_ts=at(off),
                    timestamp_trusted=trusted,
                    classification="Recorded_Fact",
                ),
                source_of_truth_id="retest-" + exe,
                snapshot_id="snap",
                condition_binding="bind",
            )
        vw = VerdictHistoryWriter(repo.connection, clock=repo._clock)
        cutoff = repo.connection.execute(
            "SELECT COALESCE(MAX(ingestion_seq), 0) FROM observation WHERE execution_id = ?",
            (exe,),
        ).fetchone()[0]
        for verdict, eval_off in verdicts:
            vw.append_verdict(
                exe,
                verdict,  # type: ignore[arg-type]
                {},
                evaluation_time=at(eval_off),
                seq_cutoff=cutoff,
            )
        return exe
    finally:
        repo.close()


def _outcome(client, before: str, after: str) -> tuple[str, str]:
    resp = client.post(
        "/fix-retest", json={"before_execution_id": before, "after_execution_id": after}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body["retest_outcome"], body["retest_gate_reason"]


def test_real_scenario_run_with_recorded_end_ts_is_verified(env) -> None:
    client, db, before, base = env
    repo = open_repo(db)
    try:
        row = repo.get_execution(base)
        assert row is not None and row.end_ts is not None
    finally:
        repo.close()
    assert _outcome(client, before, base)[0] == "VERIFIED"


def test_incomplete_execution_without_end_ts_is_inconclusive_not_verified(env) -> None:
    client, db, before, base = env
    # a VERIFIED verdict after the start, a trusted observation, but NO recorded completion:
    # the evaluation time must not stand in for the missing end
    after = _retest(db, base, end_off=None)
    outcome, reason = _outcome(client, before, after)
    assert outcome == "INCONCLUSIVE" and "end timestamp" in reason


def test_verified_with_valid_evaluation_after_start_is_verified(env) -> None:
    client, db, before, base = env
    assert _outcome(client, before, _retest(db, base))[0] == "VERIFIED"


def test_evaluation_time_before_start_is_not_completion(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, start_off=60, observations=((61, True),), verdicts=(("VERIFIED", 5),))
    outcome, reason = _outcome(client, before, after)
    assert outcome == "INCONCLUSIVE" and "valid end timestamp" in reason


def test_verdict_predating_explicit_end_ts_is_not_verified(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, end_off=30, verdicts=(("VERIFIED", 5),))
    assert _outcome(client, before, after)[0] == "INCONCLUSIVE"


def test_explicit_end_ts_before_start_is_not_verified(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, start_off=10, end_off=2, verdicts=(("VERIFIED", 20),))
    assert _outcome(client, before, after)[0] == "INCONCLUSIVE"


def test_verified_after_explicit_end_ts_is_verified(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, end_off=4, verdicts=(("VERIFIED", 5),))
    assert _outcome(client, before, after)[0] == "VERIFIED"


def test_older_verified_superseded_by_current_inconclusive_is_not_verified(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, verdicts=(("VERIFIED", 5), ("INCONCLUSIVE", 9)))
    assert _outcome(client, before, after)[0] == "INCONCLUSIVE"


def test_later_appended_row_with_earlier_evaluation_time_is_not_current(env) -> None:
    client, db, before, base = env
    # appended last but evaluated earlier: the VIOLATION row is not the current verdict
    after = _retest(db, base, verdicts=(("VERIFIED", 9), ("VIOLATION", 3)))
    assert _outcome(client, before, after)[0] == "VERIFIED"


@pytest.mark.parametrize("verdict", ["VIOLATION", "PENDING", "INCONCLUSIVE"])
def test_non_verified_current_verdict_is_never_verified(env, verdict) -> None:
    client, db, before, base = env
    after = _retest(db, base, verdicts=((verdict, 5),))
    assert _outcome(client, before, after)[0] == verdict


def test_verified_with_only_untrusted_timestamp_observation_is_inconclusive(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, observations=((1, False),))
    outcome, reason = _outcome(client, before, after)
    assert outcome == "INCONCLUSIVE" and "observation" in reason


def test_verified_whose_only_observation_postdates_evaluation_is_inconclusive(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, observations=((50, True),), verdicts=(("VERIFIED", 5),))
    outcome, reason = _outcome(client, before, after)
    assert outcome == "INCONCLUSIVE" and "observation" in reason


def test_verified_with_no_observation_is_inconclusive(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, observations=())
    assert _outcome(client, before, after)[0] == "INCONCLUSIVE"


def test_verified_without_any_verdict_is_inconclusive(env) -> None:
    client, db, before, base = env
    after = _retest(db, base, verdicts=())
    assert _outcome(client, before, after)[0] == "INCONCLUSIVE"
