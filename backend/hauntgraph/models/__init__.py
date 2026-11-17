"""Domain models (Pydantic v2).

Task 2.1 landed the contract/condition models; Task 2.2 adds the evidence and
verdict record models plus the shared closed enums and the typed-ULID id
helpers. Everything is re-exported here so callers import from
``hauntgraph.models`` without reaching into submodules.
"""

from __future__ import annotations

from hauntgraph.models.contract import (
    ContractCondition,
    OutcomeContract,
    Predicate,
    PredicateOperator,
)
from hauntgraph.models.enums import (
    ChangeReferenceKind,
    ClaimAlignment,
    EvidenceClassification,
    FindingKind,
    FixEvidenceStatus,
    ObservationStatus,
    ObservationType,
    PerConditionResult,
    ReportedStatus,
    ToolOutcome,
    Verdict,
)
from hauntgraph.models.evidence import (
    ClaimAlignmentRecord,
    ExecutionClaim,
    Fix,
    ImplementationVersion,
    Observation,
    OutcomeVerdictRecord,
    Retest,
    RunManifest,
    ToolInvocation,
    VerificationFinding,
)
from hauntgraph.models.ids import (
    CLAIM_ALIGNMENT_ID_PREFIX,
    CONDITION_ID_PREFIX,
    CONTRACT_ID_PREFIX,
    EXECUTION_CLAIM_ID_PREFIX,
    FIX_ID_PREFIX,
    OBSERVATION_ID_PREFIX,
    OUTCOME_VERDICT_ID_PREFIX,
    RETEST_ID_PREFIX,
    RUN_MANIFEST_ID_PREFIX,
    TOOL_INVOCATION_ID_PREFIX,
    VERIFICATION_FINDING_ID_PREFIX,
    new_claim_alignment_id,
    new_condition_id,
    new_contract_id,
    new_execution_claim_id,
    new_fix_id,
    new_observation_id,
    new_outcome_verdict_id,
    new_retest_id,
    new_run_manifest_id,
    new_tool_invocation_id,
    new_verification_finding_id,
)

__all__ = [
    # id prefixes
    "CLAIM_ALIGNMENT_ID_PREFIX",
    "CONDITION_ID_PREFIX",
    "CONTRACT_ID_PREFIX",
    "EXECUTION_CLAIM_ID_PREFIX",
    "FIX_ID_PREFIX",
    "OBSERVATION_ID_PREFIX",
    "OUTCOME_VERDICT_ID_PREFIX",
    "RETEST_ID_PREFIX",
    "RUN_MANIFEST_ID_PREFIX",
    "TOOL_INVOCATION_ID_PREFIX",
    "VERIFICATION_FINDING_ID_PREFIX",
    # id minting helpers
    "new_claim_alignment_id",
    "new_condition_id",
    "new_contract_id",
    "new_execution_claim_id",
    "new_fix_id",
    "new_observation_id",
    "new_outcome_verdict_id",
    "new_retest_id",
    "new_run_manifest_id",
    "new_tool_invocation_id",
    "new_verification_finding_id",
    # closed enums
    "ChangeReferenceKind",
    "ClaimAlignment",
    "EvidenceClassification",
    "FindingKind",
    "FixEvidenceStatus",
    "ObservationStatus",
    "ObservationType",
    "PerConditionResult",
    "ReportedStatus",
    "ToolOutcome",
    "Verdict",
    # contract models
    "ContractCondition",
    "OutcomeContract",
    "Predicate",
    "PredicateOperator",
    # evidence / verdict records
    "ClaimAlignmentRecord",
    "ExecutionClaim",
    "Fix",
    "ImplementationVersion",
    "Observation",
    "OutcomeVerdictRecord",
    "Retest",
    "RunManifest",
    "ToolInvocation",
    "VerificationFinding",
]
