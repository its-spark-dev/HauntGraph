"""Explicit registries of supported samples and supported contracts (no plugin system)."""

from __future__ import annotations

from dataclasses import dataclass

from hauntgraph.faultlab.phantom_success import Implementation
from hauntgraph.orchestration.phantom_success_slice import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    SCENARIO,
)


@dataclass(frozen=True)
class Sample:
    id: str
    scenario: str
    implementation: Implementation
    contract_name: str
    contract_version: str
    description: str


SAMPLES: dict[str, Sample] = {
    s.id: s
    for s in (
        Sample(
            "phantom_success:buggy",
            SCENARIO,
            "buggy",
            CONTRACT_NAME,
            CONTRACT_VERSION,
            "Agent claims success but its write is rolled back (fault on: VIOLATION/OVERCLAIM)",
        ),
        Sample(
            "phantom_success:corrected",
            SCENARIO,
            "corrected",
            CONTRACT_NAME,
            CONTRACT_VERSION,
            "Agent retries and commits the write (VERIFIED/MATCH)",
        ),
        Sample(
            "phantom_success:kiro_repair_target",
            SCENARIO,
            "kiro_repair_target",
            CONTRACT_NAME,
            CONTRACT_VERSION,
            "LOCAL Kiro repair target; starts identical to buggy (not in the REST API)",
        ),
    )
}

#: Contracts the sample path can evaluate against: (name, version).
SUPPORTED_CONTRACTS: tuple[tuple[str, str], ...] = ((CONTRACT_NAME, CONTRACT_VERSION),)


def supported_contract_specs() -> list[str]:
    return [f"{n}@{v}" for n, v in SUPPORTED_CONTRACTS]


def parse_contract_spec(spec: str, default_version: str) -> tuple[str, str]:
    """Split ``NAME[@VERSION]``; a missing version means the sample's default."""
    name, sep, version = spec.partition("@")
    return name, (version if sep else default_version)
