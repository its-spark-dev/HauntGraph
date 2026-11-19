"""``POST /fix-retest`` (Task 12.1).

The comparison is computed from STORED manifests with ``check_equivalence`` and
``verify_fix_evidence``. The client contributes two execution ids, an optional
claimed commit id (strictly validated) and a ``prove_fix`` flag; the Git
repository path comes only from server configuration.

Error matrix: 404 unknown execution id (or missing manifest); 400 malformed
request; 409 manifests not equivalent. Everything else is 200, including a plain
comparison with no Git evidence (``fix_evidence_status = unverified``) and a
``prove_fix=true`` request whose proof guard fails (``proof_requested_but_unverified``).
"""

from __future__ import annotations

import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import ApiError, not_found
from hauntgraph.api.schemas import (
    RETEST_ID_PATTERN,
    EquivalenceView,
    FieldMatchView,
    FixRetestComparison,
    FixRetestRequest,
    FixRetestSide,
    fixture_notice_for,
)
from hauntgraph.api.views import current_state
from hauntgraph.engine.equivalence import EquivalenceResult, check_equivalence
from hauntgraph.engine.git_verify import FixEvidence, verify_fix_evidence
from hauntgraph.engine.history import VerdictHistoryWriter, select_current
from hauntgraph.faultlab.phantom_success import repo_relative_source_path
from hauntgraph.models.evidence import RunManifest
from hauntgraph.store.repository import EvidenceRepository, StoredFixRetest

SettingsDep = Annotated[ApiSettings, Depends(get_settings)]

router = APIRouter(tags=["fix-retest"])


def _equivalence_view(eq: EquivalenceResult) -> EquivalenceView:
    return EquivalenceView(
        equivalent=eq.equivalent,
        field_matches=dict(eq.field_matches),
        field_details=[
            FieldMatchView(field=d.field, before=d.before, after=d.after, matches=d.matches)
            for d in eq.field_details
        ],
        before_digest=eq.before_digest.digest,
        after_digest=eq.after_digest.digest,
    )


def _side(repo: EvidenceRepository, execution_id: str, manifest: RunManifest) -> FixRetestSide:
    execution = repo.get_execution(execution_id)
    assert execution is not None
    verdict, alignment = current_state(repo, execution_id)
    return FixRetestSide(
        execution_id=execution_id,
        implementation_version_label=manifest.implementation_version_label,
        report_db_identity=manifest.report_db_identity,
        is_fixture=execution.is_fixture,
        current_verdict=verdict,
        current_alignment=alignment,
        observation_ids=[o.id for o in repo.list_observations(execution_id)],
        finding_ids=[f.id for f in repo.list_findings(execution_id)],
    )


def _retest_gate(repo: EvidenceRepository, after: FixRetestSide) -> tuple[str, str]:
    """Retest VERIFIED gate (R8.4, R8.6): VERIFIED only with start, a recorded end, >=1 observation
    and a stored VERIFIED verdict (which requires every required condition satisfied);
    a VERIFIED verdict without the evidence gate, or no verdict at all, is INCONCLUSIVE."""
    row = repo.get_execution(after.execution_id)
    current = select_current(VerdictHistoryWriter(repo.connection).history(after.execution_id))
    verdict = current.verdict if current else None
    if current is None or verdict is None:
        return "INCONCLUSIVE", "the retest execution has no evaluated verdict"
    if verdict != "VERIFIED":
        return verdict, "the retest verdict is not VERIFIED"
    missing = []
    start = row.start_ts if row is not None else None
    if start is None:
        missing.append("start timestamp")
    # The end is the genuine completion time recorded when the run returned (Task 13.4).
    # Evaluation time is NEVER a substitute: an execution without end_ts is incomplete.
    # The end must not precede the start and the verdict must not predate it.
    end = row.end_ts if row is not None else None
    if end is None:
        missing.append("end timestamp (execution not recorded as completed)")
    elif start is not None and (end < start or current.evaluation_time < end):
        missing.append("valid end timestamp")
    # only observations visible to the verdict (as-of its evaluation_time and seq_cutoff),
    # active and with a trusted timestamp count as the run's recorded observations
    if not any(
        o.status == "active"
        and o.timestamp_trusted
        and o.capture_ts <= current.evaluation_time
        and o.ingestion_seq <= current.seq_cutoff
        for o in repo.list_observations(after.execution_id)
    ):
        missing.append("observation")
    if missing:
        return "INCONCLUSIVE", "retest lacks " + ", ".join(missing)
    return "VERIFIED", "start, end and observations recorded; all required conditions satisfied"


def _comparison(
    repo: EvidenceRepository,
    settings: ApiSettings,
    stored: StoredFixRetest,
    before_m: RunManifest,
    after_m: RunManifest,
    eq: EquivalenceResult,
) -> FixRetestComparison:
    claimed = stored.change_reference if stored.change_reference_kind == "git_sha" else None
    fix: FixEvidence = verify_fix_evidence(
        before_m,
        after_m,
        claimed,
        repo_path=settings.git_repo_path,
        source_path_for_label=repo_relative_source_path,
    )
    # the stored (server-verified at POST time) status can only lower, never raise, the result
    status = fix.status if stored.fix_evidence_status == "verified_git" else "unverified"
    before = _side(repo, stored.execution_before_id, before_m)
    after = _side(repo, stored.execution_after_id, after_m)
    outcome, gate_reason = _retest_gate(repo, after)
    return FixRetestComparison(
        fix_retest_id=stored.retest_id,
        before_execution_id=stored.execution_before_id,
        after_execution_id=stored.execution_after_id,
        before=before,
        after=after,
        equivalence_ok=eq.equivalent,
        equivalence=_equivalence_view(eq),
        source_changed=fix.source_changed,
        fix_case=fix.fix_case,
        fix_evidence_status=status,
        git_confirmed=fix.git_confirmed and status == "verified_git",
        claimed_change_reference=fix.change_reference,
        reason=fix.reason,
        proof_requested_but_unverified=stored.proof_requested and status != "verified_git",
        retest_outcome=outcome,
        retest_gate_reason=gate_reason,
        fixture_notice=fixture_notice_for(before.is_fixture or after.is_fixture),
    )


def _reference(fix: FixEvidence, before_m: RunManifest, after_m: RunManifest) -> tuple[str, str]:
    """The persisted change reference: the claimed commit, else a digest of the sources."""
    if fix.change_reference:
        return fix.change_reference, "git_sha"
    basis = f"{before_m.source_digest}->{after_m.source_digest}"
    return hashlib.sha256(basis.encode()).hexdigest(), "diff_hash"


@router.post("/fix-retest", response_model=FixRetestComparison)
def fix_retest(body: FixRetestRequest, settings: SettingsDep) -> FixRetestComparison:
    with open_repo(settings) as repo:
        manifests: dict[str, RunManifest] = {}
        for eid in (body.before_execution_id, body.after_execution_id):
            if repo.get_execution(eid) is None:
                raise not_found("execution", eid)
            manifest = repo.get_manifest(eid)
            if manifest is None:
                raise not_found("manifest for execution", eid)
            manifests[eid] = manifest
        before_m = manifests[body.before_execution_id]
        after_m = manifests[body.after_execution_id]
        eq = check_equivalence(before_m, after_m)
        if not eq.equivalent:
            raise ApiError(
                409,
                "not_equivalent",
                "the executions are not equivalent: "
                + ", ".join(sorted(k for k, ok in eq.field_matches.items() if not ok))
                + " differ",
                {"equivalence": _equivalence_view(eq).model_dump()},
            )
        fix = verify_fix_evidence(
            before_m,
            after_m,
            body.claimed_change_reference,
            repo_path=settings.git_repo_path,
            source_path_for_label=repo_relative_source_path,
        )
        reference, kind = _reference(fix, before_m, after_m)
        stored = repo.insert_fix_retest(
            execution_before_id=body.before_execution_id,
            execution_after_id=body.after_execution_id,
            change_reference=reference,
            change_reference_kind=kind,
            fix_evidence_status=fix.status,
            equivalence_ok=eq.equivalent,
            proof_requested=body.prove_fix,
        )
        return _comparison(repo, settings, stored, before_m, after_m, eq)


@router.get("/fix-retest/{fix_retest_id}", response_model=FixRetestComparison)
def get_fix_retest(
    fix_retest_id: Annotated[str, Path(pattern=RETEST_ID_PATTERN)], settings: SettingsDep
) -> FixRetestComparison:
    with open_repo(settings) as repo:
        stored = repo.get_fix_retest(fix_retest_id)
        if stored is None:
            raise not_found("fix-retest", fix_retest_id)
        before_m = repo.get_manifest(stored.execution_before_id)
        after_m = repo.get_manifest(stored.execution_after_id)
        if before_m is None or after_m is None:
            raise not_found("manifest for fix-retest", fix_retest_id)
        return _comparison(
            repo, settings, stored, before_m, after_m, check_equivalence(before_m, after_m)
        )
