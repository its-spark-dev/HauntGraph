"""The ``verify-artifact`` pipeline (Task 14.2).

Verifies ONE local JSON artifact against a DECLARED local contract through the
SAME core verdict engine as the sample path. Only existing building blocks are
used: ``persist_contract``, ``insert_execution`` (``is_fixture=False``: this is a
real user artifact, not a laboratory fixture), ``insert_claim`` (only when the
operator passes ``--claim``; an UNTRUSTED claim), the independent
:class:`~hauntgraph.artifact.checker.LocalArtifactChecker`, and
``evaluate_and_persist`` (Stage 1 with the repository verifier and the bound
contract version, aggregation, then alignment derived after the verdict).

The caller supplies only: two confined local paths, the allowed root, an optional
claim status, a byte limit and evidence-DB options. There is no way to supply
observations, observation types, provenance, verdicts, digests, classifications
or ``is_fixture``. This module is never imported by the API.
"""

from __future__ import annotations

import sqlite3
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hauntgraph.api.views import current_state, evidence_view
from hauntgraph.artifact.checker import LocalArtifactChecker
from hauntgraph.artifact.contract_file import ContractFileError, parse_contract_file
from hauntgraph.artifact.scope import (
    ConfinedFile,
    InputRejectedError,
    confine,
    effective_max_bytes,
    resolve_root,
)
from hauntgraph.cli.errors import (
    EXIT_ARTIFACT,
    EXIT_CONTRACT,
    EXIT_USAGE,
    CliError,
    environment_unavailable,
)
from hauntgraph.cli.evaluate import prepare_db_path
from hauntgraph.engine.clock import ManualClock, clock_backing_of
from hauntgraph.engine.contract_validation import persist_contract
from hauntgraph.models.contract import OutcomeContract
from hauntgraph.models.evidence import ExecutionClaim
from hauntgraph.orchestration.evaluation import evaluate_and_persist
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.store.repository import EvidenceRepository

SCHEMA_VERSION = "hauntgraph.cli.verify_artifact.v1"
SCENARIO = "local_artifact"
IMPLEMENTATION_LABEL = "local-artifact-v1"

FIXTURE_NOTE = "Local user artifact; verified by the independent local-artifact checker."
GIT_NOTE = (
    "No Git proof is involved: this evaluation checks the state of one local file "
    "against a declared contract; it makes no claim about source changes or commits."
)
CLAIM_NOTE = (
    "UNTRUSTED claim supplied by the user on the command line. It is shown for "
    "comparison only and is never evidence of the outcome; the independent section "
    "is computed without it."
)
NO_CLAIM_NOTE = "No claim was supplied, so no claim exists and Claim_Alignment is NOT_ASSESSABLE."
STATIC_NOTE = (
    "The artifact is static local state: it was read once at the end of each "
    "observation window, so a failed condition is an authoritative negative."
)


def _artifact_error(err: InputRejectedError, *, what: str) -> CliError:
    return CliError(EXIT_ARTIFACT, "artifact_rejected", err.message, reason=err.reason, input=what)


def _contract_error(reason: str, message: str) -> CliError:
    return CliError(EXIT_CONTRACT, "invalid_contract_file", message, reason=reason)


def default_db_path() -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    name = f"cli_verify_artifact_{stamp}_{uuid.uuid4().hex[:8]}.sqlite3"
    return Path(tempfile.gettempdir()) / "hauntgraph" / "cli" / name


@dataclass(frozen=True)
class VerifyArtifactRequest:
    artifact: str
    contract_file: str
    allow_root: str | None = None
    claim: str | None = None
    max_bytes: int | None = None
    db: Path | None = None
    overwrite: bool = False


def load_contract(raw_path: str, root: str, limit: int) -> OutcomeContract:
    """Read and validate the declared contract file (all failures are exit 3)."""
    try:
        data = confine(raw_path, root, limit, "contract file").read()
    except InputRejectedError as err:
        raise _contract_error(err.reason, f"contract file rejected: {err.message}") from err
    try:
        return parse_contract_file(data)
    except ContractFileError as err:
        raise _contract_error(err.reason, err.message) from err


def verify_artifact(req: VerifyArtifactRequest) -> dict[str, Any]:
    """Run the pipeline and return the result document. Raises :class:`CliError`."""
    limit = effective_max_bytes(req.max_bytes)
    try:
        root = resolve_root(req.allow_root)
    except InputRejectedError as err:
        raise CliError(EXIT_USAGE, "invalid_allow_root", err.message) from err
    contract = load_contract(req.contract_file, root, limit)
    try:
        artifact = confine(req.artifact, root, limit, "artifact")
    except InputRejectedError as err:
        raise _artifact_error(err, what="artifact") from err

    path = req.db if req.db is not None else default_db_path()
    prepare_db_path(path, req.overwrite)
    clock = ManualClock(start=LOGICAL_START)
    try:
        repo = EvidenceRepository.open(str(path), clock=clock)
    except (OSError, sqlite3.Error) as exc:
        raise environment_unavailable(
            f"evidence DB cannot be created at {path} ({type(exc).__name__})", path=str(path)
        ) from exc
    try:
        try:
            execution_id = _run(repo, clock, contract, artifact, req.claim)
        except InputRejectedError as err:
            raise _artifact_error(err, what="artifact") from err
        return build_document(repo, contract, execution_id, artifact, limit, path)
    except CliError:
        repo.close()
        path.unlink(missing_ok=True)  # no verdict was produced: do not leave a half-built DB
        raise
    finally:
        repo.close()


def _run(
    repo: EvidenceRepository,
    clock: ManualClock,
    contract: OutcomeContract,
    artifact: ConfinedFile,
    claim: str | None,
) -> str:
    stored = persist_contract(repo.connection, contract, clock=clock)
    window_start = clock.now()
    execution_id = repo.insert_execution(
        stored.id,
        stored.version,
        SCENARIO,
        IMPLEMENTATION_LABEL,
        is_fixture=False,
        start_ts=window_start,
        clock_backing=clock_backing_of(clock),
    )
    if claim is not None:
        repo.insert_claim(
            ExecutionClaim(
                execution_id=execution_id,
                reported_status=claim,  # type: ignore[arg-type]  # argparse choices
                detail={"status": claim, "note": "supplied by the user via --claim (untrusted)"},
                capture_ts=clock.now(),
                ingestion_seq=0,
                ingestion_ts=clock.now(),
            )
        )
    # One read per condition at logical window expiry (no sleeping): a failed
    # condition is therefore an authoritative negative on this static local state.
    clock.advance(max(c.observation_window_ms for c in stored.conditions))
    for cond in stored.conditions:
        LocalArtifactChecker(
            artifact=artifact,
            repo=repo,
            clock=clock,
            condition=cond,
            contract_version=stored.version,
        ).check(
            execution_id=execution_id,
            window_start=window_start,
            window_ms=cond.observation_window_ms,
        )
    evaluate_and_persist(repo, clock, execution_id)
    # No ``complete_execution``: verify-artifact has no agent run and so no genuine
    # completion event (the artifact is static state read at logical window expiry, which
    # is an observation time, not a completion). ``end_ts`` stays NULL rather than being
    # invented. Such executions have no manifest and are never Fix/Retest subjects.
    return execution_id


def build_document(
    repo: EvidenceRepository,
    contract: OutcomeContract,
    execution_id: str,
    artifact: ConfinedFile,
    limit: int,
    db_path: Path,
) -> dict[str, Any]:
    """Project the stored records into the output document (read-only)."""
    ev = evidence_view(repo, execution_id)
    verdict, alignment = current_state(repo, execution_id)
    if verdict is None or alignment is None:  # pragma: no cover - always written
        raise RuntimeError("no verdict was persisted")
    observations = [o.model_dump(mode="json") for o in ev.observations]
    findings = [
        {
            "id": f.id,
            "kind": f.kind,
            "classification": f.classification,
            "condition_id": f.condition_id,
            "evidence_ids": list(f.observation_ids),
            "note": f.note,
        }
        for f in ev.findings
    ]
    claims = [c.model_dump(mode="json") for c in ev.claims]
    for c in claims:
        c["trust"] = "untrusted_user_claim"
    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": {
            "kind": "local_user_json_artifact",
            "size_bytes": artifact.size,
            "max_bytes": limit,
            "semantics": STATIC_NOTE,
        },
        "contract": {
            "name": contract.name,
            "version": contract.version,
            "id": contract.id,
            "conditions": [
                {
                    "id": c.id,
                    "observable_source": c.observable_source,
                    "operator": c.predicate.operator,
                    "expected": c.predicate.expected,
                    "required": c.required,
                    "observation_window_ms": c.observation_window_ms,
                }
                for c in contract.conditions
            ],
        },
        "fixture": {"is_fixture": False, "notice": FIXTURE_NOTE},
        "git_proof": {"involved": False, "note": GIT_NOTE},
        "reported": {
            "trust": "untrusted_user_claim",
            "claim_supplied": bool(claims),
            "note": CLAIM_NOTE if claims else NO_CLAIM_NOTE,
            "claims": claims,
        },
        "verified": {
            "outcome_verdict": verdict.model_dump(mode="json"),
            "claim_alignment": alignment.model_dump(mode="json"),
            "observations": observations,
            "findings": findings,
        },
        "identifiers": {
            "execution_id": execution_id,
            "contract_id": contract.id,
            "verdict_record_id": verdict.id,
            "alignment_record_id": alignment.id,
            "claim_ids": [c["id"] for c in claims],
            "observation_ids": [o["id"] for o in observations],
            "finding_ids": [f["id"] for f in findings],
            "evidence_db_path": str(db_path),
        },
    }


def render_text(doc: dict[str, Any]) -> str:
    v, r, i = doc["verified"], doc["reported"], doc["identifiers"]
    verdict, align = v["outcome_verdict"], v["claim_alignment"]
    contract = doc["contract"]
    lines = [
        "HauntGraph verify-artifact: one local JSON artifact",
        f"[LOCAL ARTIFACT] {doc['fixture']['notice']}",
        f"Contract: {contract['name']}@{contract['version']}",
        "",
        "== REPORTED BY THE USER (claim, UNTRUSTED) ==",
    ]
    if r["claims"]:
        for c in r["claims"]:
            lines.append(f"  claim {c['id']}: status={c['reported_status']} [{c['trust']}]")
    else:
        lines.append("  no claim supplied")
    lines += [
        "",
        "== INDEPENDENT OUTCOME (checked by the independent local-artifact checker; "
        "never derived from the claim) ==",
        f"  Outcome_Verdict: {verdict['verdict']}",
    ]
    by_id = {c["id"]: c for c in contract["conditions"]}
    for cond, res in sorted(verdict["per_condition"].items()):
        src = by_id.get(cond, {}).get("observable_source", "?")
        lines.append(f"    condition {cond} ({src}): {res}")
    lines.append(f"  Claim_Alignment: {align['alignment']}")
    lines.append("  Observations:")
    for o in v["observations"]:
        lines.append(
            f"    {o['id']} type={o['observation_type']} snapshot={o['provenance']['snapshot_id']}"
            f" is_fixture={o['is_fixture']} provenance_verified={o['provenance']['verified']}"
        )
    lines.append("  Findings:")
    for f in v["findings"]:
        lines.append(f"    {f['id']} kind={f['kind']} evidence={f['evidence_ids']}")
        lines.append(f"      {f['note']}")
    lines += [
        "",
        "== IDENTIFIERS ==",
        f"  execution_id:        {i['execution_id']}",
        f"  contract_id:         {i['contract_id']}",
        f"  verdict_record_id:   {i['verdict_record_id']}",
        f"  alignment_record_id: {i['alignment_record_id']}",
        f"  evidence_db_path:    {i['evidence_db_path']} (retained)",
        "",
        doc["artifact"]["semantics"],
        doc["git_proof"]["note"],
    ]
    return "\n".join(lines)
