"""Result models for the Phantom_Success vertical slice (Task 10.1).

Every model is a Pydantic model with stable field names so a future frontend or
API can consume the JSON unchanged. Every id in these models is READ BACK from
the Evidence_Store after persistence; nothing here is produced from in-memory
pipeline objects, and nothing is a hard-coded expected value.

``is_fixture`` / ``evidence_is_fixture`` carry the laboratory-fixture label:
all slice data comes from the Fault_Lab and is never a real-world observation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

#: Version of the JSON shape of :class:`SliceResult`.
SCHEMA_VERSION = "hauntgraph.slice.v1"

#: Honest label for what the Before/After comparison is.
COMPARISON_LABEL = (
    "two already-committed implementations compared under identical task, contract, "
    "inputs and fault configuration (not a development-time fix)"
)

FIXTURE_NOTICE = "Laboratory fixture data from the Fault_Lab; not a real-world observation."


class ObservationSummary(BaseModel):
    id: str
    observation_type: str
    condition_id: str | None
    capture_ts: datetime
    ingestion_seq: int
    snapshot_id: str | None
    source_of_truth_id: str | None
    producer_id: str | None
    is_fixture: bool | None
    row_count: int | None = None


class ClaimSummary(BaseModel):
    id: str
    reported_status: str
    capture_ts: datetime
    detail: dict[str, Any] = Field(default_factory=dict)


class ToolInvocationSummary(BaseModel):
    id: str
    tool_name: str
    attempt_number: int
    outcome: str
    capture_ts: datetime


class VerdictSummary(BaseModel):
    id: str
    verdict: str
    per_condition: dict[str, str]
    evaluation_time: datetime
    seq_cutoff: int
    recorded_at: datetime


class AlignmentSummary(BaseModel):
    id: str
    alignment: str
    recorded_at: datetime


class FindingSummary(BaseModel):
    id: str
    kind: str
    classification: str
    condition_id: str | None
    observation_ids: list[str]
    note: str


class ManifestSummary(BaseModel):
    id: str
    task_identity: str
    contract_id: str
    contract_version: str
    logical_input_digest: str
    fault_config_digest: str
    fault_seed: int
    implementation_version_label: str
    source_digest: str | None
    change_reference: str | None
    report_db_identity: str


class RunSummary(BaseModel):
    """One run (before or after), read back from the store."""

    role: str  # "before" | "after"
    implementation: str  # "buggy" | "corrected"
    execution_id: str
    implementation_version_label: str
    report_db_identity: str
    is_fixture: bool
    evidence_is_fixture: bool
    window_start: datetime
    window_ms: int
    manifest: ManifestSummary
    claims: list[ClaimSummary]
    tool_invocations: list[ToolInvocationSummary]
    observations: list[ObservationSummary]
    current_verdict: VerdictSummary
    verdict_history: list[VerdictSummary]
    alignment: AlignmentSummary
    alignment_history: list[AlignmentSummary]
    findings: list[FindingSummary]


class EquivalenceSummary(BaseModel):
    equivalent: bool
    field_matches: dict[str, bool]
    before_digest: str
    after_digest: str


class FixEvidenceSummary(BaseModel):
    status: str
    fix_case: str
    source_changed: bool
    git_confirmed: bool
    change_reference: str | None
    reason: str


class Comparison(BaseModel):
    label: str = COMPARISON_LABEL
    before_verdict: str
    after_verdict: str
    before_alignment: str
    after_alignment: str
    equivalence: EquivalenceSummary
    fix_evidence: FixEvidenceSummary
    source_digests_differ: bool


class ContractSummary(BaseModel):
    id: str
    name: str
    version: str
    condition_ids: list[str]
    observation_window_ms: int


class ExpectationCheck(BaseModel):
    """One expected-outcome check, computed from the persisted evidence."""

    name: str
    passed: bool
    detail: str


class SliceResult(BaseModel):
    schema_version: str = SCHEMA_VERSION
    scenario: str = "phantom_success"
    fixture_notice: str = FIXTURE_NOTICE
    clock_mode: str
    evidence_db_path: str
    contract: ContractSummary
    before: RunSummary
    after: RunSummary
    comparison: Comparison
    checks: list[ExpectationCheck] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True iff every expectation check passed."""
        return bool(self.checks) and all(c.passed for c in self.checks)

    def all_ids(self) -> dict[str, list[str]]:
        """Every persisted id mentioned in the result, grouped by table."""
        ids: dict[str, list[str]] = {
            "execution": [],
            "run_manifest": [],
            "execution_claim": [],
            "tool_invocation": [],
            "observation": [],
            "outcome_verdict": [],
            "claim_alignment": [],
            "verification_finding": [],
        }
        for run in (self.before, self.after):
            ids["execution"].append(run.execution_id)
            ids["run_manifest"].append(run.manifest.id)
            ids["execution_claim"] += [c.id for c in run.claims]
            ids["tool_invocation"] += [t.id for t in run.tool_invocations]
            ids["observation"] += [o.id for o in run.observations]
            ids["outcome_verdict"] += [v.id for v in run.verdict_history]
            ids["claim_alignment"] += [a.id for a in run.alignment_history]
            ids["verification_finding"] += [f.id for f in run.findings]
            for f in run.findings:
                ids["observation"] += f.observation_ids
        return ids


def render_json(result: SliceResult) -> str:
    """Serialise ``result`` to indented JSON."""
    return result.model_dump_json(indent=2)


def _short(value: str, n: int = 12) -> str:
    return value if len(value) <= n else value[:n] + "…"


def _render_run(run: RunSummary) -> list[str]:
    title = "BEFORE" if run.role == "before" else "AFTER "
    lines = [
        f"  {title}  {run.implementation_version_label} ({run.implementation})",
        f"    execution      {run.execution_id}  (fixture={run.is_fixture})",
        f"    report DB      {run.report_db_identity} (isolated, torn down)",
        f"    source digest  {_short(run.manifest.source_digest or '-', 16)}",
        "    claim          "
        + (", ".join(f"{c.reported_status} ({c.id})" for c in run.claims) or "none"),
        "    tool calls     "
        + (", ".join(f"#{t.attempt_number} {t.outcome}" for t in run.tool_invocations) or "none"),
        "    observations   "
        + (
            ", ".join(
                f"{o.observation_type}"
                + (f"[rows={o.row_count}]" if o.row_count is not None else "")
                for o in run.observations
            )
            or "none"
        ),
        f"    VERDICT        {run.current_verdict.verdict}  ({run.current_verdict.id})",
        f"    ALIGNMENT      {run.alignment.alignment}  ({run.alignment.id})",
        "    findings       " + (", ".join(f"{f.kind}({f.id})" for f in run.findings) or "none"),
    ]
    return lines


def render_summary(result: SliceResult) -> str:
    """Concise human-readable Before/After summary."""
    cmp_ = result.comparison
    lines = [
        "HauntGraph Phantom_Success vertical slice",
        f"  {result.fixture_notice}",
        f"  contract {result.contract.name} v{result.contract.version} ({result.contract.id})",
        f"  clock mode: {result.clock_mode}",
        "",
        *_render_run(result.before),
        "",
        *_render_run(result.after),
        "",
        "  COMPARISON",
        f"    {cmp_.label}",
        f"    agent claimed success in both runs; independent verdicts: "
        f"{cmp_.before_verdict} -> {cmp_.after_verdict}",
        f"    claim alignment: {cmp_.before_alignment} -> {cmp_.after_alignment}",
        f"    equivalence (6 fields): {cmp_.equivalence.equivalent}",
        f"    fix evidence: {cmp_.fix_evidence.status} ({cmp_.fix_evidence.fix_case})",
        "",
        "  CHECKS (computed from persisted evidence)",
        *[f"    [{'ok' if c.passed else 'FAIL'}] {c.name}: {c.detail}" for c in result.checks],
        "",
        f"  evidence DB (retained for inspection): {result.evidence_db_path}",
        f"  RESULT: {'PASS' if result.ok else 'FAIL'}",
    ]
    return "\n".join(lines)


__all__ = [
    "COMPARISON_LABEL",
    "SCHEMA_VERSION",
    "AlignmentSummary",
    "ClaimSummary",
    "Comparison",
    "ContractSummary",
    "EquivalenceSummary",
    "ExpectationCheck",
    "FindingSummary",
    "FixEvidenceSummary",
    "ManifestSummary",
    "ObservationSummary",
    "RunSummary",
    "SliceResult",
    "ToolInvocationSummary",
    "VerdictSummary",
    "render_json",
    "render_summary",
]
