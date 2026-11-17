"""Typed-ULID identifier helpers shared across the model layer.

Every evidence record carries a **stable, unique, immutable** identifier: a
type-prefixed ULID (e.g. ``obs_01J...``). ULIDs are lexicographically sortable
by creation time, which the timeline uses only as a deterministic tie-break
when two events share a Capture_Timestamp. The id is assigned on insert and
never changes.

This module centralizes the prefix constants and the minting helper so every
record type mints ids the same way. ``contract.py`` (Task 2.1) re-exports the
contract/condition helpers from here for backwards compatibility.
"""

from __future__ import annotations

from ulid import ULID

#: ULID type prefixes for stable, human-identifiable ids, one per record type.
CONTRACT_ID_PREFIX = "ctr_"
EXECUTION_ID_PREFIX = "exe_"
CONDITION_ID_PREFIX = "cnd_"
EXECUTION_CLAIM_ID_PREFIX = "clm_"
OBSERVATION_ID_PREFIX = "obs_"
TOOL_INVOCATION_ID_PREFIX = "tli_"
VERIFICATION_FINDING_ID_PREFIX = "fnd_"
OUTCOME_VERDICT_ID_PREFIX = "vdt_"
CLAIM_ALIGNMENT_ID_PREFIX = "aln_"
RUN_MANIFEST_ID_PREFIX = "mft_"
FIX_ID_PREFIX = "fix_"
RETEST_ID_PREFIX = "rtt_"


def new_id(prefix: str) -> str:
    """Return a new type-prefixed ULID string, e.g. ``ctr_01J...``."""
    return f"{prefix}{ULID()}"


def new_contract_id() -> str:
    """Mint a new ``ctr_``-prefixed OutcomeContract id."""
    return new_id(CONTRACT_ID_PREFIX)


def new_execution_id() -> str:
    """Mint a new ``exe_``-prefixed Execution id."""
    return new_id(EXECUTION_ID_PREFIX)


def new_condition_id() -> str:
    """Mint a new ``cnd_``-prefixed ContractCondition id."""
    return new_id(CONDITION_ID_PREFIX)


def new_execution_claim_id() -> str:
    """Mint a new ``clm_``-prefixed ExecutionClaim id."""
    return new_id(EXECUTION_CLAIM_ID_PREFIX)


def new_observation_id() -> str:
    """Mint a new ``obs_``-prefixed Observation id."""
    return new_id(OBSERVATION_ID_PREFIX)


def new_tool_invocation_id() -> str:
    """Mint a new ``tli_``-prefixed ToolInvocation id."""
    return new_id(TOOL_INVOCATION_ID_PREFIX)


def new_verification_finding_id() -> str:
    """Mint a new ``fnd_``-prefixed VerificationFinding id."""
    return new_id(VERIFICATION_FINDING_ID_PREFIX)


def new_outcome_verdict_id() -> str:
    """Mint a new ``vdt_``-prefixed OutcomeVerdictRecord id."""
    return new_id(OUTCOME_VERDICT_ID_PREFIX)


def new_claim_alignment_id() -> str:
    """Mint a new ``aln_``-prefixed ClaimAlignmentRecord id."""
    return new_id(CLAIM_ALIGNMENT_ID_PREFIX)


def new_run_manifest_id() -> str:
    """Mint a new ``mft_``-prefixed RunManifest id."""
    return new_id(RUN_MANIFEST_ID_PREFIX)


def new_fix_id() -> str:
    """Mint a new ``fix_``-prefixed Fix id."""
    return new_id(FIX_ID_PREFIX)


def new_retest_id() -> str:
    """Mint a new ``rtt_``-prefixed Retest id."""
    return new_id(RETEST_ID_PREFIX)
