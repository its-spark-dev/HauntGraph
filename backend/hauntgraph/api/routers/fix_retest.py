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

from typing import Annotated

from fastapi import APIRouter, Depends

from hauntgraph.api.config import ApiSettings
from hauntgraph.api.deps import get_settings, open_repo
from hauntgraph.api.errors import ApiError, not_found
from hauntgraph.api.schemas import (
    EquivalenceView,
    FieldMatchView,
    FixRetestComparison,
    FixRetestRequest,
    FixRetestSide,
)
from hauntgraph.api.views import current_state
from hauntgraph.engine.equivalence import EquivalenceResult, check_equivalence
from hauntgraph.engine.git_verify import verify_fix_evidence
from hauntgraph.models.evidence import RunManifest
from hauntgraph.store.repository import EvidenceRepository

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
        )
        return FixRetestComparison(
            before_execution_id=body.before_execution_id,
            after_execution_id=body.after_execution_id,
            before=_side(repo, body.before_execution_id, before_m),
            after=_side(repo, body.after_execution_id, after_m),
            equivalence_ok=eq.equivalent,
            equivalence=_equivalence_view(eq),
            source_changed=fix.source_changed,
            fix_case=fix.fix_case,
            fix_evidence_status=fix.status,
            git_confirmed=fix.git_confirmed,
            claimed_change_reference=fix.change_reference,
            reason=fix.reason,
            proof_requested_but_unverified=body.prove_fix and fix.status != "verified_git",
        )
