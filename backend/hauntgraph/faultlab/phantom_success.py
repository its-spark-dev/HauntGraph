"""Shared Phantom_Success definitions for the buggy and corrected runs (Task 9.4).

Both implementations run THE SAME logical task under THE SAME seeded fault
configuration. This module owns only what they share:

* :func:`phantom_task`: the one task definition (same ``task_identity``, same
  inputs);
* :func:`default_fault_policy` / :func:`fault_config_digest`: the one fault
  configuration and its digest;
* :func:`build_persistence_tools`: the registry whose ``persist_report`` tool
  performs the genuine SQLite attempt (``execute_persistence_attempt``);
* :func:`record_claim`: records an agent's ``AgentResult`` as a genuine
  ``ExecutionClaim`` through ``EvidenceRepository.insert_claim``;
* :func:`build_manifest`: builds a ``RunManifest`` whose six equivalence fields
  are identical across implementations while ``implementation_version_label``
  and ``source_digest`` differ.

It contains no scenario runner and no verdict logic; wiring is Task 10.1.

**Source digest.** ``source_digest`` is computed on the server as the sha256 of
the bytes of the implementation's source file (``impl_buggy.py`` or
``impl_corrected.py``) read from disk here. No caller-supplied value is used.
``change_reference`` is ``None`` unless the server observes that the source file is
tracked and byte-identical at HEAD of its own configured repository (Correction #4).

**Claim detail.** Only keys on ``ALLOWLIST['claim']`` survive redaction. This
module writes ``status``, ``reported`` and ``detail``.

**Fixture tagging (R6.9/R11.7).** All data produced by these scenarios is a
laboratory/example fixture and must never be presented as a real-world
production observation. Observations carry their own ``is_fixture`` flag, which
the repository DERIVES from the server-controlled ``execution.is_fixture`` row
(:func:`make_scenario_checker` passes None; an explicit conflicting value is
rejected with ``FixtureClassificationError``). ``ExecutionClaim`` and
``ToolInvocation`` have NO ``is_fixture`` field: they inherit fixture status
from their parent ``execution`` row (``execution_id -> execution.is_fixture``).
:func:`scenario_evidence_is_fixture` checks that rule: True only if the
execution row is fixture AND every Observation of that execution is a fixture.
Limitation: claims and tool invocations are not individually tagged (a possible
later schema decision). The stored observation flag is covered by the provenance
MAC (v4); raw DB write access can still relabel rows.

**Evidence boundary.** A claim is the agent's untrusted self-report. Nothing here
writes Observations or feeds Stage 1, aggregation or a verdict.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from hauntgraph.engine.clock import VirtualClock
from hauntgraph.engine.git_verify import head_commit_if_file_matches
from hauntgraph.faultlab.agent import AgentResult, TaskDefinition, ToolRegistry
from hauntgraph.faultlab.checker import IndependentChecker
from hauntgraph.faultlab.fault import (
    PERSIST_TOOL_NAME,
    SeededFaultPolicy,
    execute_persistence_attempt,
)
from hauntgraph.faultlab.report_db import RunReportDB
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.evidence import ExecutionClaim, RunManifest
from hauntgraph.store.repository import EvidenceRepository

Implementation = Literal["buggy", "corrected", "kiro_repair_target"]
#: Implementations the public REST API accepts. ``kiro_repair_target`` is LOCAL only
#: (CLI and scripts); the API request schema keeps its own ``buggy|corrected`` enum.
PUBLIC_IMPLEMENTATIONS: tuple[str, ...] = ("buggy", "corrected")

#: Stable id of the one logical task both implementations run.
TASK_IDENTITY = "phantom_success.persist_report.v1"
#: The report content both implementations persist.
REPORT_CONTENT = "phantom-success-report"
#: Default seed of the shared fault configuration.
DEFAULT_FAULT_SEED = 1234

#: Per-implementation (version label, source file name next to this module).
_IMPLEMENTATIONS: dict[str, tuple[str, str]] = {
    "buggy": ("buggy-v1", "impl_buggy.py"),
    "corrected": ("corrected-v1", "impl_corrected.py"),
    "kiro_repair_target": ("kiro-repair-target-v1", "impl_kiro_repair_target.py"),
}
#: Where the implementation files live relative to the repository root.
_SOURCE_DIR_IN_REPO = "backend/hauntgraph/faultlab"

#: The ExecutionClaim detail keys this module writes (all on ALLOWLIST['claim']).
CLAIM_DETAIL_KEYS: tuple[str, ...] = ("status", "reported", "detail")


def canonical_digest(value: Any) -> str:
    """Return sha256 over sorted-key, compact JSON of ``value``."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def phantom_task() -> TaskDefinition:
    """Return the single shared task definition."""
    return TaskDefinition(
        task_identity=TASK_IDENTITY,
        tool_name=PERSIST_TOOL_NAME,
        payload={"content": REPORT_CONTENT},
    )


def logical_input_digest(task: TaskDefinition) -> str:
    """Digest of the task's canonicalized logical inputs."""
    return canonical_digest({"tool_name": task.tool_name, "payload": task.payload})


def default_fault_policy(seed: int = DEFAULT_FAULT_SEED) -> SeededFaultPolicy:
    """The shared fault configuration: a transient fault on the first write."""
    return SeededFaultPolicy(seed=seed, enabled=True, fault_on_attempt=1)


def fault_config(policy: SeededFaultPolicy) -> dict[str, Any]:
    """Canonical mapping describing ``policy`` (the input of the digest)."""
    return {
        "policy": "SeededFaultPolicy",
        "seed": policy.seed,
        "enabled": policy.enabled,
        "fault_on_attempt": policy.fault_on_attempt,
        "fault_every_attempt": policy.fault_every_attempt,
    }


def fault_config_digest(policy: SeededFaultPolicy) -> str:
    """Digest of the fault configuration."""
    return canonical_digest(fault_config(policy))


def build_persistence_tools(
    *,
    db: RunReportDB,
    repo: EvidenceRepository,
    execution_id: str,
    policy: SeededFaultPolicy,
    clock: VirtualClock,
) -> ToolRegistry:
    """Registry with the genuine ``persist_report`` tool bound to this run.

    The tool takes ``{"content": str, "attempt_number": int}`` and performs one
    real BEGIN/INSERT/(ROLLBACK|COMMIT) attempt, recording one ToolInvocation.
    """

    def persist_report(payload: dict[str, Any]) -> Any:
        return execute_persistence_attempt(
            db=db,
            repo=repo,
            execution_id=execution_id,
            attempt_number=int(payload["attempt_number"]),
            policy=policy,
            clock=clock,
            content=str(payload["content"]),
        )

    return ToolRegistry({PERSIST_TOOL_NAME: persist_report})


def record_claim(
    repo: EvidenceRepository,
    execution_id: str,
    result: AgentResult,
    clock: VirtualClock,
) -> ExecutionClaim:
    """Record the agent's self-report as a genuine ExecutionClaim (untrusted)."""
    status = "success" if result.reported_success else "failure"
    claim = ExecutionClaim(
        execution_id=execution_id,
        reported_status=status,
        detail={
            "status": status,
            "reported": result.reported_success,
            "detail": result.detail or "",
        },
        capture_ts=clock.now(),
        ingestion_seq=0,
        ingestion_ts=clock.now(),
    )
    return repo.insert_claim(claim)


def make_scenario_checker(
    *,
    db: RunReportDB,
    repo: EvidenceRepository,
    clock: VirtualClock,
    condition: ContractCondition,
    contract_version: str,
) -> IndependentChecker:
    """Build the scenario checker; its fixture flag derives from the execution row."""
    return IndependentChecker(
        db=db,
        repo=repo,
        clock=clock,
        condition=condition,
        contract_version=contract_version,
        is_fixture=None,
    )


def scenario_evidence_is_fixture(repo: EvidenceRepository, execution_id: str) -> bool:
    """Read-only: True iff the execution row and all its Observations are fixtures.

    Claims and tool invocations inherit via ``execution_id``. Returns False for an
    unknown execution.
    """
    conn = repo.connection
    row = conn.execute("SELECT is_fixture FROM execution WHERE id = ?", (execution_id,)).fetchone()
    if row is None or not row[0]:
        return False
    flags = conn.execute(
        "SELECT is_fixture FROM observation WHERE execution_id = ?", (execution_id,)
    ).fetchall()
    return all(bool(f[0]) for f in flags)


def implementation_source_path(implementation: Implementation) -> Path:
    """Path of the implementation's source file (next to this module)."""
    return Path(__file__).resolve().parent / _IMPLEMENTATIONS[implementation][1]


def compute_source_digest(implementation: Implementation) -> str:
    """Server-side sha256 of the implementation's source bytes read from disk."""
    return hashlib.sha256(implementation_source_path(implementation).read_bytes()).hexdigest()


def repo_relative_source_path(label: str) -> str | None:
    """Server-side repo-relative path of the implementation with version ``label``.

    None for an unknown label. Derived only from the fixed registry, never from a client.
    """
    for _impl, (known_label, filename) in _IMPLEMENTATIONS.items():
        if known_label == label:
            return f"{_SOURCE_DIR_IN_REPO}/{filename}"
    return None


def observe_change_reference(
    implementation: Implementation, source_digest: str, repo_path: str | os.PathLike[str] | None
) -> tuple[str | None, str]:
    """Server-observed ``change_reference`` for a run, with the reason when None.

    The full HEAD sha of the server-controlled repository, only if the implementation
    file is tracked and byte-identical at HEAD (so ``source_digest`` provably belongs to
    that commit). No client value is involved.
    """
    if repo_path is None:
        return None, "no server-controlled Git repository configured"
    rel = repo_relative_source_path(_IMPLEMENTATIONS[implementation][0])
    return head_commit_if_file_matches(repo_path, rel, source_digest)


def build_manifest(
    *,
    implementation: Implementation,
    execution_id: str,
    contract_id: str,
    contract_version: str,
    task: TaskDefinition,
    policy: SeededFaultPolicy,
    db: RunReportDB,
    created_at: datetime,
    git_repo_path: str | os.PathLike[str] | None = None,
) -> RunManifest:
    """Build the RunManifest for one run (not persisted here).

    The six equivalence fields depend only on the shared task, contract and
    fault configuration, so they are identical across implementations. Only
    ``implementation_version_label`` and the server-computed ``source_digest``
    differ. ``change_reference`` is the server-observed HEAD commit when
    ``git_repo_path`` (server configuration) is given and the source file is tracked and
    byte-identical at HEAD (see :func:`observe_change_reference`); otherwise ``None``.
    """
    source_digest = compute_source_digest(implementation)
    change_reference, _reason = observe_change_reference(
        implementation, source_digest, git_repo_path
    )
    return RunManifest(
        execution_id=execution_id,
        task_identity=task.task_identity,
        contract_id=contract_id,
        contract_version=contract_version,
        logical_input_digest=logical_input_digest(task),
        fault_config_digest=fault_config_digest(policy),
        fault_seed=policy.seed,
        implementation_version_label=_IMPLEMENTATIONS[implementation][0],
        source_digest=source_digest,
        change_reference=change_reference,
        report_db_identity=db.report_db_identity,
        created_at=created_at,
    )


__all__ = [
    "CLAIM_DETAIL_KEYS",
    "DEFAULT_FAULT_SEED",
    "REPORT_CONTENT",
    "TASK_IDENTITY",
    "Implementation",
    "build_manifest",
    "build_persistence_tools",
    "canonical_digest",
    "compute_source_digest",
    "PUBLIC_IMPLEMENTATIONS",
    "default_fault_policy",
    "fault_config",
    "fault_config_digest",
    "implementation_source_path",
    "logical_input_digest",
    "make_scenario_checker",
    "observe_change_reference",
    "repo_relative_source_path",
    "phantom_task",
    "record_claim",
    "scenario_evidence_is_fixture",
]
