"""Closed enums shared across the evidence/verdict model layer.

Every enum here is **closed** to exactly the approved value set from the
design's Data Models section. They are defined once and reused by the record
models in ``evidence.py`` so there is a single source of truth for the allowed
states and so Pydantic rejects any out-of-enum value.

Design guardrails these enums encode:

* ``ReportedStatus`` keeps ``unknown`` and ``non_terminal`` as first-class
  values (they feed ``NOT_ASSESSABLE`` claim alignment later).
* ``ObservationType`` keeps ``provisional_negative`` and
  ``authoritative_negative`` strictly distinct — only an authoritative negative
  can establish a VIOLATION (absence of evidence is not a verified negative).
* ``EvidenceClassification`` is the single four-value classification every
  evidence item carries exactly one of.
"""

from __future__ import annotations

from typing import Literal

#: An Execution's self-reported outcome. ``unknown``/``non_terminal`` are kept
#: distinct because they drive NOT_ASSESSABLE alignment downstream (never a
#: fabricated MATCH/OVERCLAIM).
ReportedStatus = Literal["success", "failure", "unknown", "non_terminal"]

#: The Observation discriminator the verdict engine iterates on. This lives on
#: the Observation (independent capture) and is orthogonal to ``Finding.kind``.
#: ``provisional_negative`` must never by itself cause a VIOLATION; only
#: ``authoritative_negative`` can.
ObservationType = Literal[
    "positive",
    "provisional_negative",
    "authoritative_negative",
    "checker_error",
]

#: Lifecycle status of an Observation. Only ``active`` Observations are
#: evaluated; ``superseded``/``absent`` rows are retained, never deleted (R5).
ObservationStatus = Literal["active", "superseded", "absent"]

#: Exactly one of these classifies every evidence item. An item classified
#: ``Hypothesis`` or ``Unknown`` is never rendered as a ``Recorded_Fact``.
EvidenceClassification = Literal[
    "Recorded_Fact",
    "Deterministic_Finding",
    "Hypothesis",
    "Unknown",
]

#: Outcome of a single tool attempt (one ToolInvocation per attempt).
ToolOutcome = Literal["committed", "failed", "rolled_back"]

#: What a VerificationFinding records. Orthogonal to ``ObservationType``.
FindingKind = Literal[
    "support",
    "evidence_gap",
    "checker_error",
    "conflict",
    "untrusted_timestamp",
    "conflicting_claims",
]

#: The aggregate Outcome_Verdict for an Execution (append-only history).
Verdict = Literal["VERIFIED", "VIOLATION", "PENDING", "INCONCLUSIVE"]

#: Per-condition result recorded inside an OutcomeVerdictRecord.
PerConditionResult = Literal["SATISFIED", "VIOLATION", "PENDING", "INCONCLUSIVE"]

#: Alignment between the self-reported claim and the independent verdict.
#: Derived after and independently of the verdict; never feeds it.
ClaimAlignment = Literal["MATCH", "OVERCLAIM", "UNDERCLAIM", "NOT_ASSESSABLE"]

#: Kind of change reference a Fix carries.
ChangeReferenceKind = Literal["git_sha", "diff_hash"]

#: Server-verified fix evidence status. Only ``verified_git`` proves a genuine
#: development-time fix; a client label/SHA alone is ``unverified``.
FixEvidenceStatus = Literal["verified_git", "unverified"]
