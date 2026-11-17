"""The ``evaluate --sample`` pipeline (Task 14.1).

Runs the REAL agent through the existing single-run pipeline into a NEW evidence
DB, then READS BACK everything from that store. The verdict and alignment come only
from :func:`hauntgraph.orchestration.evaluation.evaluate_and_persist` (called inside
``run_single_implementation``); this module never computes or adjusts a verdict and
never passes a claim, observation or classification into the engine. The operator
supplies only: sample id, contract name/version, fault on/off, seed and file paths.

The evidence DB path is operator-supplied on the local command line only. It is never
taken from remote input and is not part of any API.
"""

from __future__ import annotations

import sqlite3
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hauntgraph.api.schemas import FIXTURE_NOTICE
from hauntgraph.api.views import current_state, evidence_view
from hauntgraph.cli.errors import (
    CliError,
    environment_unavailable,
    unknown_contract,
    unsupported_sample,
)
from hauntgraph.cli.samples import (
    SAMPLES,
    SUPPORTED_CONTRACTS,
    Sample,
    parse_contract_spec,
    supported_contract_specs,
)
from hauntgraph.engine.clock import ManualClock
from hauntgraph.faultlab.phantom_success import DEFAULT_FAULT_SEED
from hauntgraph.orchestration.phantom_success_slice import LOGICAL_START
from hauntgraph.orchestration.single_run import (
    IsolatedEnvironmentUnavailableError,
    ScenarioContractConflictError,
    SingleRunResult,
    get_or_create_scenario_contract,
    run_single_implementation,
)
from hauntgraph.store.repository import EvidenceRepository

SCHEMA_VERSION = "hauntgraph.cli.evaluate.v1"
GIT_NOTE = (
    "No Git proof is involved: this evaluation verifies an outcome observed by the "
    "independent checker; it makes no claim about source changes or commits."
)
CLAIM_NOTE = (
    "UNTRUSTED self-report by the agent. It is shown for comparison only and is never "
    "evidence of the outcome; the verified section is computed without it."
)


def default_db_path() -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    name = f"cli_evaluate_{stamp}_{uuid.uuid4().hex[:8]}.sqlite3"
    return Path(tempfile.gettempdir()) / "hauntgraph" / "cli" / name


def resolve_sample(sample_id: str) -> Sample:
    sample = SAMPLES.get(sample_id)
    if sample is None:
        raise unsupported_sample(sample_id, sorted(SAMPLES))
    return sample


def resolve_contract(sample: Sample, spec: str | None) -> tuple[str, str]:
    if spec is None:
        return sample.contract_name, sample.contract_version
    name, version = parse_contract_spec(spec, sample.contract_version)
    if (name, version) not in SUPPORTED_CONTRACTS:
        raise unknown_contract(spec, supported_contract_specs())
    return name, version


def prepare_db_path(path: Path, overwrite: bool) -> bool:
    """Validate the evidence DB path; return True if an existing file was removed."""
    removed = False
    try:
        if path.exists() or path.is_symlink():
            if not overwrite:
                raise environment_unavailable(
                    f"evidence DB already exists: {path} (use --overwrite to replace it)",
                    path=str(path),
                )
            if not path.is_file() or path.is_symlink():
                raise environment_unavailable(
                    f"refusing to overwrite a non-regular file: {path}", path=str(path)
                )
            path.unlink()
            removed = True
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise environment_unavailable(
            f"evidence DB path is not writable: {path} ({type(exc).__name__})", path=str(path)
        ) from exc
    return removed


def _open_repo(path: Path, clock: ManualClock) -> EvidenceRepository:
    try:
        return EvidenceRepository.open(str(path), clock=clock)
    except (OSError, sqlite3.Error) as exc:
        raise environment_unavailable(
            f"evidence DB cannot be created at {path} ({type(exc).__name__})", path=str(path)
        ) from exc


@dataclass(frozen=True)
class EvaluateRequest:
    sample: str
    contract: str | None = None
    fault: str = "on"
    seed: int | None = None
    db: Path | None = None
    overwrite: bool = False


def evaluate_sample(req: EvaluateRequest) -> dict[str, Any]:
    """Run the sample and return the result document. Raises :class:`CliError`."""
    sample = resolve_sample(req.sample)
    resolve_contract(sample, req.contract)
    seed = DEFAULT_FAULT_SEED if req.seed is None else req.seed
    path = req.db if req.db is not None else default_db_path()
    prepare_db_path(path, req.overwrite)

    clock = ManualClock(start=LOGICAL_START)
    repo = _open_repo(path, clock)
    try:
        try:
            contract = get_or_create_scenario_contract(repo, clock)
            run = run_single_implementation(
                repo,
                clock,
                contract,
                sample.implementation,
                seed=seed,
                fault_enabled=req.fault == "on",
            )
        except IsolatedEnvironmentUnavailableError as exc:
            raise environment_unavailable(str(exc)) from exc
        except ScenarioContractConflictError as exc:
            raise unknown_contract(f"{contract_label(sample)}", supported_contract_specs()) from exc
        return build_document(repo, sample, run, path)
    except CliError:
        path.unlink(missing_ok=True)  # no verdict was produced: do not leave a half-built DB
        raise
    finally:
        repo.close()


def contract_label(sample: Sample) -> str:
    return f"{sample.contract_name}@{sample.contract_version}"


def build_document(
    repo: EvidenceRepository, sample: Sample, run: SingleRunResult, db_path: Path
) -> dict[str, Any]:
    """Project the stored records into the output document (read-only)."""
    eid = run.execution_id
    ev = evidence_view(repo, eid)
    verdict, alignment = current_state(repo, eid)
    manifest = repo.get_manifest(eid)
    if verdict is None or alignment is None:  # pragma: no cover - the pipeline always writes both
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
    invocations = [t.model_dump(mode="json") for t in ev.tool_invocations]
    return {
        "schema_version": SCHEMA_VERSION,
        "sample": {
            "id": sample.id,
            "scenario": sample.scenario,
            "implementation": run.implementation,
            "implementation_version_label": run.implementation_version_label,
            "fault": "on" if run.fault_enabled else "off",
            "seed": run.seed,
        },
        "contract": {
            "name": sample.contract_name,
            "version": run.contract_version,
            "id": run.contract_id,
        },
        "fixture": {"is_fixture": True, "notice": FIXTURE_NOTICE},
        "git_proof": {"involved": False, "note": GIT_NOTE},
        "reported": {
            "trust": "untrusted_self_report",
            "note": CLAIM_NOTE,
            "claims": claims,
            "tool_invocations": invocations,
        },
        "verified": {
            "outcome_verdict": verdict.model_dump(mode="json"),
            "claim_alignment": alignment.model_dump(mode="json"),
            "observations": observations,
            "findings": findings,
        },
        "identifiers": {
            "execution_id": eid,
            "manifest_id": manifest.id if manifest else None,
            "report_db_identity": run.report_db_identity,
            "contract_id": run.contract_id,
            "verdict_record_id": verdict.id,
            "alignment_record_id": alignment.id,
            "claim_ids": [c["id"] for c in claims],
            "tool_invocation_ids": [t["id"] for t in invocations],
            "observation_ids": [o["id"] for o in observations],
            "finding_ids": [f["id"] for f in findings],
            "evidence_db_path": str(db_path),
        },
    }


def render_text(doc: dict[str, Any]) -> str:
    s, v, r, i = doc["sample"], doc["verified"], doc["reported"], doc["identifiers"]
    verdict, align = v["outcome_verdict"], v["claim_alignment"]
    lines = [
        f"HauntGraph evaluate: {s['id']} (fault {s['fault']}, seed {s['seed']})",
        f"[FIXTURE] {doc['fixture']['notice']}",
        f"Contract: {doc['contract']['name']}@{doc['contract']['version']}",
        "",
        "== REPORTED BY THE AGENT (self-report, UNTRUSTED) ==",
    ]
    for c in r["claims"]:
        lines.append(f"  claim {c['id']}: status={c['reported_status']} [{c['trust']}]")
    for t in r["tool_invocations"]:
        lines.append(f"  tool {t['tool_name']} attempt {t['attempt_number']}: {t['outcome']}")
    lines += [
        "",
        "== INDEPENDENT OUTCOME (checked by the independent checker; "
        "never derived from the claim) ==",
        f"  Outcome_Verdict: {verdict['verdict']}",
    ]
    for cond, res in sorted(verdict["per_condition"].items()):
        lines.append(f"    condition {cond}: {res}")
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
        f"  manifest_id:         {i['manifest_id']}",
        f"  report_db_identity:  {i['report_db_identity']}",
        f"  verdict_record_id:   {i['verdict_record_id']}",
        f"  alignment_record_id: {i['alignment_record_id']}",
        f"  evidence_db_path:    {i['evidence_db_path']} (retained)",
        "",
        doc["git_proof"]["note"],
    ]
    return "\n".join(lines)
