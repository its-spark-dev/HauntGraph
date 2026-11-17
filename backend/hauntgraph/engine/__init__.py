"""Verification_Engine (verdict evaluation and claim alignment).

The Virtual_Clock abstraction (Task 4.1) lives in :mod:`hauntgraph.engine.clock`
and is re-exported here, alongside the Stage-1 per-condition evaluation (Task
6.1, :mod:`hauntgraph.engine.stage1`) and the manifest equivalence check (Task
13.1, :mod:`hauntgraph.engine.equivalence`). Aggregation and claim-alignment
logic are implemented in later tasks (7.x).
"""

from __future__ import annotations

from hauntgraph.engine.binding import (
    AmbiguousVersionBindingError,
    NoBoundVersionError,
    VersionBindingError,
    bind_execution_contract,
    make_absent_source_resolver,
)
from hauntgraph.engine.clock import (
    AcceleratedClock,
    ManualClock,
    RealTimeClock,
    TestClock,
    VirtualClock,
)
from hauntgraph.engine.equivalence import (
    EquivalenceResult,
    FieldDigest,
    FieldMatch,
    check_equivalence,
)
from hauntgraph.engine.git_verify import FixEvidence, verify_fix_evidence
from hauntgraph.engine.identity import (
    DEFAULT_TRUSTED_PRODUCERS,
    IdentityKey,
    SnapshotIdentity,
    TrustedProvenanceIdentity,
    condition_binding_digest,
    is_irreconcilable,
)
from hauntgraph.engine.stage1 import ConditionEvaluation, evaluate_condition

__all__ = [
    "DEFAULT_TRUSTED_PRODUCERS",
    "condition_binding_digest",
    "AcceleratedClock",
    "AmbiguousVersionBindingError",
    "ConditionEvaluation",
    "EquivalenceResult",
    "FieldDigest",
    "FieldMatch",
    "FixEvidence",
    "IdentityKey",
    "ManualClock",
    "NoBoundVersionError",
    "RealTimeClock",
    "SnapshotIdentity",
    "TestClock",
    "TrustedProvenanceIdentity",
    "VersionBindingError",
    "VirtualClock",
    "bind_execution_contract",
    "check_equivalence",
    "evaluate_condition",
    "is_irreconcilable",
    "make_absent_source_resolver",
    "verify_fix_evidence",
]
