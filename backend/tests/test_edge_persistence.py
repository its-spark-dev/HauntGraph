"""Task 11.2: duplicate / invalid persistence requests and failures injected mid-transaction.

Real file-backed SQLite databases under ``tmp_path``. Faults are real SQLite triggers
(``RAISE(ABORT)``) created through an independent connection, so they fire INSIDE the
repository's own multi-statement transactions, after the earlier statements (counter
UPDATE, parent row, first link, ...) already ran. No repository code is mocked.

Neighbours (not duplicated): ``test_ingestion_atomicity`` (observation insert fails after the
counter UPDATE), ``test_committed_cutoff_supersession`` (failed supersession),
``test_contract_tx_safety`` (persist_contract via an in-memory proxy),
``test_repository::test_manifest_insert_only`` (single-connection duplicate manifest),
``test_repository_execution::test_insert_finding_once_keeps_original_id`` (single connection),
``test_fixture_provenance`` (single-threaded, in-memory relabel checks).
"""

from __future__ import annotations

import sqlite3
import threading

import pytest
from hauntgraph.engine.alignment import derive_claim_alignment, select_latest_alignment
from hauntgraph.engine.clock import ManualClock
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab import IndependentChecker, RunReportDB, scenario_evidence_is_fixture
from hauntgraph.faultlab import checker as checker_module
from hauntgraph.models.contract import ContractCondition, OutcomeContract, Predicate
from hauntgraph.models.evidence import RunManifest, VerificationFinding
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.store.repository import EvidenceRepository, ManifestAlreadyExistsError
from hauntgraph.store.schema import enable_foreign_keys

from tests.edge_support import (
    T0,
    WINDOW_MS,
    allocated_seqs,
    claim,
    committed_counter,
    count_rows,
    exec_sql,
    fk_violations,
    make_file_world,
    ms,
    no_leaks,  # noqa: F401  (fixture)
    open_repo,
    plain_observation,
    run_threads,
    tool,
)
from tests.trusted_fixtures import trusted_observation

pytestmark = pytest.mark.usefixtures("no_leaks")


def _manifest(w, **overrides) -> RunManifest:
    fields = dict(
        execution_id=w.execution_id,
        task_identity="task-1",
        contract_id=w.contract.id,
        contract_version="1",
        logical_input_digest="in-digest",
        fault_config_digest="fault-digest",
        fault_seed=7,
        implementation_version_label="impl-a",
        source_digest="src-a",
        report_db_identity="run-a",
        created_at=T0,
    )
    fields.update(overrides)
    return RunManifest(**fields)


def _abort_trigger(name: str, table: str, *, when: str = "", event: str = "INSERT") -> str:
    cond = f"WHEN {when} " if when else ""
    return (
        f"CREATE TRIGGER {name} BEFORE {event} ON {table} {cond}"
        "BEGIN SELECT RAISE(ABORT, 'injected failure'); END;"
    )


# -- 4. duplicate / invalid persistence requests ------------------------------


def test_concurrent_duplicate_manifest_inserts_keep_exactly_one_unchanged_row(tmp_path) -> None:
    """Two connections race to insert a manifest for one execution: exactly one wins, the
    other gets ManifestAlreadyExistsError, the stored row is the winner's and stays
    unchanged on a later duplicate, and no ingestion seq is consumed."""
    w = make_file_world(tmp_path)
    counter_before = committed_counter(w.path)

    def worker(i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        manifest = _manifest(w, task_identity=f"task-{i}", report_db_identity=f"run-{i}")
        try:
            start.wait()
            try:
                return ("won", repo.insert_manifest(manifest))
            except ManifestAlreadyExistsError:
                return ("duplicate", manifest)
        finally:
            repo.close()

    results, errors = run_threads([worker, worker])
    assert errors == []
    assert sorted(kind for kind, _ in results) == ["duplicate", "won"]
    (winner,) = [m for kind, m in results if kind == "won"]

    third = open_repo(w.path)
    try:
        with pytest.raises(ManifestAlreadyExistsError):
            third.insert_manifest(_manifest(w, task_identity="hijack", fault_seed=999))
        assert third.get_manifest(w.execution_id) == winner
    finally:
        third.close()
    assert count_rows(w.path, "run_manifest") == 1
    assert committed_counter(w.path) == counter_before


def test_manifest_for_unknown_execution_is_not_reported_as_a_duplicate(tmp_path) -> None:
    """Invariant: ManifestAlreadyExistsError means a manifest ALREADY EXISTS. A manifest for
    an execution that does not exist is a foreign-key failure and must surface as such,
    not be mislabelled as a duplicate. Nothing is persisted either way."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        with pytest.raises(Exception) as excinfo:  # noqa: PT011 - the class is the assertion
            repo.insert_manifest(_manifest(w, execution_id="exe_does_not_exist"))
        assert isinstance(
            excinfo.value, sqlite3.IntegrityError
        ), f"expected the FK failure, got {type(excinfo.value).__name__}: {excinfo.value}"
        assert count_rows(w.path, "run_manifest") == 0
    finally:
        repo.close()


def test_insert_finding_once_keeps_original_id_across_connections(tmp_path) -> None:
    """An equivalent finding (same natural key, observation ids in another order) written
    from a second connection returns the ORIGINAL id and adds no rows; a finding with a
    different note is a different finding."""
    w = make_file_world(tmp_path)
    xid, cond_id = w.execution_id, w.condition.id
    first_conn, second_conn = open_repo(w.path), open_repo(w.path)
    try:
        o1 = first_conn.insert_observation(plain_observation(xid, cond_id))
        o2 = first_conn.insert_observation(plain_observation(xid, cond_id))

        def finding(ids, note="n"):
            return VerificationFinding(
                execution_id=xid,
                condition_id=cond_id,
                observation_ids=ids,
                kind="support",
                classification="Deterministic_Finding",
                note=note,
            )

        original = first_conn.insert_finding_once(finding([o1.id, o2.id]))
        again = second_conn.insert_finding_once(finding([o2.id, o1.id]))
        assert again.id == original.id
        assert (
            count_rows(w.path, "verification_finding"),
            count_rows(w.path, "finding_observation"),
        ) == (1, 2)
        other = second_conn.insert_finding_once(finding([o1.id, o2.id], note="different"))
        assert other.id != original.id
        assert count_rows(w.path, "verification_finding") == 2
    finally:
        first_conn.close()
        second_conn.close()


def test_duplicate_contract_name_and_version_is_rejected_atomically(tmp_path) -> None:
    """UNIQUE(name, version): a second contract with the same name+version (different id,
    two conditions) fails and leaves neither a contract nor a condition behind; the first
    contract is intact and the same name with another version is accepted."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        clash = OutcomeContract(
            name="edge",
            version="1",
            conditions=[
                ContractCondition(observable_source="a", predicate=Predicate(operator="exists")),
                ContractCondition(observable_source="b", predicate=Predicate(operator="exists")),
            ],
        )
        with pytest.raises(sqlite3.IntegrityError):
            persist_contract(repo.connection, clash, clock=ManualClock(start=T0))
        assert not repo.connection.in_transaction
        assert (
            count_rows(w.path, "outcome_contract"),
            count_rows(w.path, "contract_condition"),
        ) == (1, 1)
        assert repo.get_contract(w.contract.id) == w.contract
        v2 = clash.model_copy(update={"version": "2"})
        persist_contract(repo.connection, v2, clock=ManualClock(start=T0))
        assert count_rows(w.path, "contract_condition") == 3
    finally:
        repo.close()


@pytest.mark.parametrize(
    "kind", ["claim", "tool", "observation-unknown-execution", "observation-unknown-condition"]
)
def test_ingestion_for_unknown_parent_leaves_counter_and_tables_unchanged(tmp_path, kind) -> None:
    """A foreign-key failure on any ingestion path (raised AFTER the counter UPDATE inside
    the transaction) rolls the counter back: no row, no burned seq, no open transaction,
    and the next valid insert takes the very next number."""
    w = make_file_world(tmp_path)
    xid = w.execution_id
    repo = open_repo(w.path)
    try:
        repo.insert_claim(claim(xid))
        baseline = committed_counter(w.path)
        tables_before = {
            t: count_rows(w.path, t) for t in ("observation", "execution_claim", "tool_invocation")
        }
        with pytest.raises(sqlite3.IntegrityError):
            if kind == "claim":
                repo.insert_claim(claim("exe_missing"))
            elif kind == "tool":
                repo.insert_tool_invocation(tool("exe_missing"))
            elif kind == "observation-unknown-execution":
                repo.insert_observation(plain_observation("exe_missing", w.condition.id))
            else:
                repo.insert_observation(plain_observation(xid, "cnd_missing"))
        assert committed_counter(w.path) == baseline
        assert {t: count_rows(w.path, t) for t in tables_before} == tables_before
        assert not repo.connection.in_transaction
        assert repo.insert_claim(claim(xid)).ingestion_seq == baseline + 1
        assert allocated_seqs(w.path) == list(range(1, baseline + 2))
    finally:
        repo.close()


def test_finding_referencing_unknown_observation_leaves_no_partial_rows(tmp_path) -> None:
    """A finding whose second observation link violates the FK is rolled back as a whole:
    no finding row and no link row (not even for the valid first observation)."""
    w = make_file_world(tmp_path)
    xid, cond_id = w.execution_id, w.condition.id
    repo = open_repo(w.path)
    try:
        real = repo.insert_observation(plain_observation(xid, cond_id))
        bad = VerificationFinding(
            execution_id=xid,
            condition_id=cond_id,
            observation_ids=[real.id, "obs_missing"],
            kind="support",
            classification="Deterministic_Finding",
            note="dangling link",
        )
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_finding_once(bad)
        assert (
            count_rows(w.path, "verification_finding"),
            count_rows(w.path, "finding_observation"),
        ) == (0, 0)
        assert not repo.connection.in_transaction
        no_execution = bad.model_copy(update={"execution_id": "exe_missing", "observation_ids": []})
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_finding(no_execution)
        assert count_rows(w.path, "verification_finding") == 0
    finally:
        repo.close()


def test_verdict_and_alignment_append_for_unknown_execution_leave_no_rows(tmp_path) -> None:
    """History appends for a nonexistent execution fail on the FK and leave no row; the
    writer's connection stays usable; evaluate_and_persist refuses it before any write."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        writer = VerdictHistoryWriter(repo.connection, ManualClock(start=T0))
        with pytest.raises(sqlite3.IntegrityError):
            writer.append_verdict("exe_missing", "VERIFIED", {}, evaluation_time=T0, seq_cutoff=0)
        with pytest.raises(sqlite3.IntegrityError):
            writer.append_alignment("exe_missing", "MATCH")
        with pytest.raises(ValueError, match="not found"):
            evaluate_and_persist(repo, ManualClock(start=T0), "exe_missing")
        assert (count_rows(w.path, "outcome_verdict"), count_rows(w.path, "claim_alignment")) == (
            0,
            0,
        )
        assert not repo.connection.in_transaction
        writer.append_verdict(w.execution_id, "PENDING", {}, evaluation_time=T0, seq_cutoff=0)
        writer.append_alignment(w.execution_id, "NOT_ASSESSABLE")
        assert (count_rows(w.path, "outcome_verdict"), count_rows(w.path, "claim_alignment")) == (
            1,
            1,
        )
    finally:
        repo.close()


# -- foreign keys and the checker's read-only connection ----------------------


def test_every_repository_connection_enforces_foreign_keys(tmp_path) -> None:
    """PRAGMA foreign_keys=1 on every connection the repository ends up owning: file,
    in-memory, a wrapped raw connection that had it OFF, and one per worker thread. The
    repository exposes no way to switch it off, and each connection really rejects a
    dangling reference."""
    w = make_file_world(tmp_path)

    def pragma(conn: sqlite3.Connection) -> int:
        return int(conn.execute("PRAGMA foreign_keys").fetchone()[0])

    raw = sqlite3.connect(w.path)
    raw.row_factory = sqlite3.Row
    assert pragma(raw) == 0  # the SQLite default the repository must not inherit
    wrapped = EvidenceRepository(raw)
    repos = [open_repo(w.path), EvidenceRepository.open_memory(), wrapped]
    try:
        for repo in repos:
            assert pragma(repo.connection) == 1
        assert not [
            n for n in dir(EvidenceRepository) if "foreign" in n.lower() or "pragma" in n.lower()
        ]
        with pytest.raises(sqlite3.IntegrityError):
            wrapped.insert_claim(claim("exe_missing"))
    finally:
        for repo in repos:
            repo.close()

    def worker(_i: int, start: threading.Barrier):
        repo = open_repo(w.path)
        try:
            start.wait()
            with pytest.raises(sqlite3.IntegrityError):
                repo.insert_tool_invocation(tool("exe_missing"))
            return pragma(repo.connection)
        finally:
            repo.close()

    results, errors = run_threads([worker] * 3)
    assert errors == [] and results == [1, 1, 1]


def test_checker_read_connection_is_read_only(tmp_path, monkeypatch) -> None:
    """The checker's own connection to the report DB cannot write. The connection is local
    to ``check()``, so a probing subclass (same real SQLite connection, only ``close`` is
    extended) attempts a write on it just before it is closed."""
    real_connect = sqlite3.connect
    probes: list[str] = []

    class Probe(sqlite3.Connection):
        def close(self) -> None:
            try:
                self.execute("INSERT INTO report (content, created_at) VALUES ('forged', 'x')")
                probes.append("WRITE SUCCEEDED")
            except sqlite3.OperationalError as exc:
                probes.append(str(exc))
            super().close()

    def spy(database, *args, **kwargs):
        if kwargs.get("uri") and "mode=ro" in str(database):
            kwargs["factory"] = Probe
        return real_connect(database, *args, **kwargs)

    monkeypatch.setattr(checker_module.sqlite3, "connect", spy)
    w = make_file_world(tmp_path)
    clock = ManualClock(start=T0)
    with RunReportDB.create() as db:
        repo = open_repo(w.path, clock)
        try:
            checker = IndependentChecker(
                db=db, repo=repo, clock=clock, condition=w.condition, contract_version="1"
            )
            obs = checker.check(execution_id=w.execution_id, window_start=T0, window_ms=WINDOW_MS)
        finally:
            repo.close()
        assert obs.observation_type == "provisional_negative"
        assert probes == ["attempt to write a readonly database"]
        conn = real_connect(db.path)
        try:
            assert conn.execute("SELECT COUNT(*) FROM report").fetchone()[0] == 0
        finally:
            conn.close()


# -- 6. fixture classification at the storage edge ----------------------------


def test_raw_sql_relabel_is_caught_by_scenario_check_and_provenance_mac(tmp_path) -> None:
    """With raw database access an observation or execution row CAN be relabelled (honest
    limit), but it never goes unnoticed: scenario_evidence_is_fixture turns False and the
    provenance MAC of a relabelled observation no longer verifies. Supersession from a
    second connection leaves flag and MAC intact."""
    w = make_file_world(tmp_path, is_fixture=True)
    xid = w.execution_id
    repo, other = open_repo(w.path), open_repo(w.path)
    try:
        obs = trusted_observation(repo, xid, w.condition, "positive", T0 + ms(100))
        assert obs.is_fixture is True and scenario_evidence_is_fixture(repo, xid)
        other.supersede_observation(obs.id)
        stored = repo.get_observation(obs.id)
        assert stored.is_fixture is True and repo.provenance_verifier().verify(stored)

        exec_sql(w.path, f"UPDATE observation SET is_fixture = 0 WHERE id = '{obs.id}'")
        relabelled = repo.get_observation(obs.id)
        assert relabelled.is_fixture is False
        assert not scenario_evidence_is_fixture(repo, xid)
        assert not repo.provenance_verifier().verify(relabelled)

        exec_sql(w.path, f"UPDATE observation SET is_fixture = 1 WHERE id = '{obs.id}'")
        assert scenario_evidence_is_fixture(repo, xid)
        assert repo.provenance_verifier().verify(repo.get_observation(obs.id))
        exec_sql(w.path, f"UPDATE execution SET is_fixture = 0 WHERE id = '{xid}'")
        assert not scenario_evidence_is_fixture(repo, xid)  # row flag disagrees with evidence
    finally:
        repo.close()
        other.close()


# -- 7. failures injected mid-transaction --------------------------------------


@pytest.mark.parametrize("kind", ["claim", "tool", "observation"])
def test_failure_after_counter_update_in_each_ingestion_path_rolls_the_seq_back(
    tmp_path, kind
) -> None:
    """A trigger aborts the evidence INSERT after the counter UPDATE ran inside the same
    transaction: counter and tables are unchanged and the next insert reuses the number."""
    w = make_file_world(tmp_path)
    xid, cond_id = w.execution_id, w.condition.id
    table = {"claim": "execution_claim", "tool": "tool_invocation", "observation": "observation"}[
        kind
    ]
    repo = open_repo(w.path)
    try:
        repo.insert_claim(claim(xid))
        baseline = committed_counter(w.path)
        exec_sql(w.path, _abort_trigger("boom", table))
        make = {
            "claim": lambda: repo.insert_claim(claim(xid)),
            "tool": lambda: repo.insert_tool_invocation(tool(xid)),
            "observation": lambda: repo.insert_observation(plain_observation(xid, cond_id)),
        }[kind]
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            make()
        assert committed_counter(w.path) == baseline
        assert not repo.connection.in_transaction
        exec_sql(w.path, "DROP TRIGGER boom")
        assert make().ingestion_seq == baseline + 1
    finally:
        repo.close()


def test_failed_insert_execution_leaves_no_row_and_connection_usable(tmp_path) -> None:
    """insert_execution is one transaction: an aborted INSERT leaves no execution row and
    no open transaction, and a retry succeeds."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        exec_sql(w.path, _abort_trigger("boom", "execution"))
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            repo.insert_execution(w.contract.id, "1", "edge", "impl", True, start_ts=T0)
        assert count_rows(w.path, "execution") == 1  # only the world's execution
        assert not repo.connection.in_transaction
        exec_sql(w.path, "DROP TRIGGER boom")
        repo.insert_execution(w.contract.id, "1", "edge", "impl", True, start_ts=T0)
        assert count_rows(w.path, "execution") == 2
    finally:
        repo.close()


@pytest.mark.parametrize("isolation_level", ["", None], ids=["default-mode", "autocommit-None"])
def test_persist_contract_failure_on_second_condition_rolls_back_in_both_modes(
    tmp_path, isolation_level
) -> None:
    """persist_contract on a REAL file connection in both transaction modes: a trigger
    aborts the second condition insert; neither the parent contract nor the first
    condition is visible from any connection."""
    w = make_file_world(tmp_path)
    exec_sql(
        w.path,
        _abort_trigger("boom", "contract_condition", when="NEW.observable_source = 'boom'"),
    )
    conn = sqlite3.connect(w.path)
    conn.isolation_level = isolation_level
    enable_foreign_keys(conn)
    contract = OutcomeContract(
        name="doomed",
        version="1",
        conditions=[
            ContractCondition(observable_source="fine", predicate=Predicate(operator="exists")),
            ContractCondition(observable_source="boom", predicate=Predicate(operator="exists")),
        ],
    )
    try:
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            persist_contract(conn, contract, clock=ManualClock(start=T0))
        assert not conn.in_transaction
    finally:
        conn.close()
    assert (count_rows(w.path, "outcome_contract"), count_rows(w.path, "contract_condition")) == (
        1,
        1,
    )


def test_failed_manifest_insert_persists_nothing_and_consumes_no_seq(tmp_path) -> None:
    """An aborted manifest INSERT leaves no row and no seq change, and a retry succeeds.
    (The repository maps ANY IntegrityError on this INSERT to ManifestAlreadyExistsError;
    see test_manifest_for_unknown_execution_is_not_reported_as_a_duplicate.)"""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    try:
        baseline = committed_counter(w.path)
        exec_sql(w.path, _abort_trigger("boom", "run_manifest"))
        with pytest.raises((ManifestAlreadyExistsError, sqlite3.DatabaseError)):
            repo.insert_manifest(_manifest(w))
        assert repo.get_manifest(w.execution_id) is None
        assert committed_counter(w.path) == baseline
        assert not repo.connection.in_transaction
        exec_sql(w.path, "DROP TRIGGER boom")
        assert repo.insert_manifest(_manifest(w)) == repo.get_manifest(w.execution_id)
    finally:
        repo.close()


def test_failed_finding_link_rolls_back_the_finding_and_earlier_links(tmp_path) -> None:
    """insert_finding / insert_finding_once: a failure on the SECOND link row (after the
    finding row and the first link were written) rolls back everything."""
    w = make_file_world(tmp_path)
    xid, cond_id = w.execution_id, w.condition.id
    repo = open_repo(w.path)
    try:
        o1 = repo.insert_observation(plain_observation(xid, cond_id))
        o2 = repo.insert_observation(plain_observation(xid, cond_id))
        exec_sql(
            w.path,
            _abort_trigger("boom", "finding_observation", when=f"NEW.observation_id = '{o2.id}'"),
        )
        finding = VerificationFinding(
            execution_id=xid,
            condition_id=cond_id,
            observation_ids=[o1.id, o2.id],
            kind="support",
            classification="Deterministic_Finding",
            note="two links",
        )
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            repo.insert_finding_once(finding)
        assert (
            count_rows(w.path, "verification_finding"),
            count_rows(w.path, "finding_observation"),
        ) == (0, 0)
        assert not repo.connection.in_transaction
        exec_sql(w.path, "DROP TRIGGER boom")
        stored = repo.insert_finding_once(finding)
        assert repo.get_finding(stored.id).observation_ids == [o1.id, o2.id]
    finally:
        repo.close()


@pytest.mark.parametrize("which", ["verdict", "alignment"])
def test_failed_history_append_leaves_no_row_and_writer_still_works(tmp_path, which) -> None:
    """VerdictHistoryWriter.append_verdict / append_alignment: an aborted INSERT leaves no
    row and no open transaction; after the fault clears the same call succeeds."""
    w = make_file_world(tmp_path)
    repo = open_repo(w.path)
    writer = VerdictHistoryWriter(repo.connection, ManualClock(start=T0))
    table = {"verdict": "outcome_verdict", "alignment": "claim_alignment"}[which]
    call = {
        "verdict": lambda: writer.append_verdict(
            w.execution_id, "PENDING", {}, evaluation_time=T0, seq_cutoff=0
        ),
        "alignment": lambda: writer.append_alignment(w.execution_id, "NOT_ASSESSABLE"),
    }[which]
    try:
        exec_sql(w.path, _abort_trigger("boom", table))
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            call()
        assert count_rows(w.path, table) == 0 and not repo.connection.in_transaction
        exec_sql(w.path, "DROP TRIGGER boom")
        call()
        assert count_rows(w.path, table) == 1
    finally:
        repo.close()


def test_evaluate_and_persist_failure_while_persisting_findings_is_atomic_and_retryable(
    tmp_path,
) -> None:
    """DOCUMENTED BEHAVIOUR (orchestration/evaluation.py): persistence of one evaluation is
    ONE transaction. If the finding insert fails, the verdict row and alignment row roll back
    with it: nothing from the failed evaluation remains (FK check clean, no open transaction).
    Retrying the same evaluation then persists exactly one verdict, one alignment and the
    findings."""
    w = make_file_world(tmp_path)
    xid = w.execution_id
    repo = open_repo(w.path)
    clock = ManualClock(start=T0)
    try:
        repo.insert_claim(claim(xid, "success"))
        pos = trusted_observation(repo, xid, w.condition, "positive", T0 + ms(500))
        cutoff = repo.committed_seq_cutoff()
        at = T0 + ms(1000)
        exec_sql(w.path, _abort_trigger("boom", "verification_finding"))
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            evaluate_and_persist(repo, clock, xid, evaluation_time=at, seq_cutoff=cutoff)
        assert not repo.connection.in_transaction
        assert VerdictHistoryWriter(repo.connection).history(xid) == []
        assert repo.list_alignments(xid) == []
        assert repo.list_findings(xid) == []
        assert fk_violations(w.path) == []
        exec_sql(w.path, "DROP TRIGGER boom")
        retry = evaluate_and_persist(repo, clock, xid, evaluation_time=at, seq_cutoff=cutoff)
        assert retry.new_verdict_row and retry.new_alignment_row
        assert len(retry.new_finding_ids) == 1
        history = VerdictHistoryWriter(repo.connection).history(xid)
        assert [v.verdict for v in history] == ["VERIFIED"]
        assert [a.alignment for a in repo.list_alignments(xid)] == ["MATCH"]
        (support,) = repo.list_findings(xid)
        assert (support.kind, support.observation_ids) == ("support", [pos.id])
        latest = select_latest_alignment(repo.list_alignments(xid))
        expected = derive_claim_alignment(select_current(history).verdict, repo.list_claims(xid))
        assert latest.alignment == expected.alignment
        assert count_rows(w.path, "outcome_verdict") == 1
    finally:
        repo.close()


def test_closing_a_connection_mid_transaction_leaves_no_half_row(tmp_path) -> None:
    """A connection closed after allocating a seq and inserting a row, but before commit,
    leaves neither: the counter and tables are unchanged, the write lock is released, and
    another connection continues with the next number."""
    w = make_file_world(tmp_path)
    xid = w.execution_id
    seeded = open_repo(w.path)
    seeded.insert_claim(claim(xid))
    seeded.close()
    baseline = committed_counter(w.path)

    dying = open_repo(w.path)
    dying.connection.execute("BEGIN IMMEDIATE")
    seq = dying._allocate_seq_in_tx()
    dying.connection.execute(
        "INSERT INTO tool_invocation (id, execution_id, tool_name, attempt_number, outcome, "
        "capture_ts, ingestion_seq, ingestion_ts) "
        "VALUES ('tli_half', ?, 't', 1, 'failed', ?, ?, ?)",
        (xid, T0.isoformat(), seq, T0.isoformat()),
    )
    assert seq == baseline + 1
    dying.close()  # mid-transaction: never committed

    assert committed_counter(w.path) == baseline
    assert count_rows(w.path, "tool_invocation") == 0
    survivor = open_repo(w.path)
    try:
        assert survivor.insert_tool_invocation(tool(xid)).ingestion_seq == baseline + 1
    finally:
        survivor.close()
    assert allocated_seqs(w.path) == list(range(1, baseline + 2))
