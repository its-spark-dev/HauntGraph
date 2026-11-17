"""Independent local-artifact checker (Task 14.2).

The sole author of Observations on the ``verify-artifact`` path. Like
:class:`hauntgraph.faultlab.checker.IndependentChecker` it is bound to ONE
``(ContractCondition, contract_version)`` and accepts no per-call predicate,
expected value, condition id, observation type, provenance or ``is_fixture``.

It reads the artifact ITSELF through the confined file handle (never from a user
claim or a CLI-supplied value), parses it, evaluates the bound predicate, and
writes the Observation ONLY through the repository's trusted writer for the
enumerated ``local_artifact_checker`` producer:

* predicate holds                                  -> ``positive``;
* evaluated and does not hold at/after the window  -> ``authoritative_negative``
  (the artifact is static local state read once at logical window expiry);
* evaluated and does not hold before the window    -> ``provisional_negative``;
* evaluation itself fails unexpectedly             -> ``checker_error`` through the
  generic (untagged) path, never an invented negative.

An artifact that is not valid UTF-8 JSON (malformed, NaN/Infinity, duplicate
keys, empty) is a normal negative ONLY for the ``artifact:json`` validity
condition (the contract explicitly asks for format validity). For a pointer
condition it cannot be observed, so it is a ``checker_error`` (INCONCLUSIVE),
never a negative and never a satisfied ``not_exists``. A file that
cannot be read at all raises :class:`InputRejectedError` (no observation).

``snapshot_id`` is ``sha256("hg-artifact-snapshot-v1:" + sha256(bytes read))``;
``source_of_truth_id`` is ``"artifact:" + sha256(resolved path)`` (a hash, never
the path). The payload only carries allowlisted, content-free keys
(``present``, ``note``, ``source``, ``checked_at``): artifact values are NEVER
stored in an Observation.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from hauntgraph.artifact.contract_file import (
    JSON_VALIDITY_SOURCE,
    SOURCE_PREFIX,
    evaluate_pointer_predicate,
    parse_pointer,
    resolve_pointer,
)
from hauntgraph.artifact.scope import ConfinedFile
from hauntgraph.engine.clock import VirtualClock
from hauntgraph.engine.identity import (
    LOCAL_ARTIFACT_CHECKER_PRODUCER,
    LOCAL_ARTIFACT_CHECKER_SOURCE,
    condition_binding_digest,
)
from hauntgraph.models.contract import ContractCondition
from hauntgraph.models.enums import ObservationType
from hauntgraph.models.evidence import Observation
from hauntgraph.store.repository import EvidenceRepository

SNAPSHOT_LABEL = "hg-artifact-snapshot-v1"
SOURCE_OF_TRUTH_PREFIX = "artifact:"


class _UnsupportedBindingError(Exception):
    """The bound source/predicate is outside the artifact vocabulary."""


class _UnobservableArtifactError(Exception):
    """The artifact bytes cannot be reliably parsed, so a pointer cannot be observed."""


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-standard JSON constant {name}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Duplicate object keys make the document ambiguous: reject instead of last-wins."""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate object key")
        out[key] = value
    return out


def snapshot_id_for(data: bytes) -> str:
    """Snapshot identity derived from the exact bytes that were read."""
    digest = hashlib.sha256(data).hexdigest()
    return hashlib.sha256(f"{SNAPSHOT_LABEL}:{digest}".encode("ascii")).hexdigest()


def source_of_truth_id_for(real_path: str) -> str:
    """``artifact:`` + sha256 of the resolved path (the path itself is never stored)."""
    return (
        SOURCE_OF_TRUTH_PREFIX
        + hashlib.sha256(real_path.encode("utf-8", "surrogateescape")).hexdigest()
    )


class LocalArtifactChecker:
    """Reads one confined local JSON artifact and records one Observation."""

    def __init__(
        self,
        *,
        artifact: ConfinedFile,
        repo: EvidenceRepository,
        clock: VirtualClock,
        condition: ContractCondition,
        contract_version: str,
    ) -> None:
        self._artifact = artifact
        self._condition = condition.model_copy(deep=True)
        self._contract_version = contract_version
        self._binding = condition_binding_digest(self._condition, contract_version)
        self._repo = repo
        self._clock = clock
        self._writer = repo.trusted_observation_writer(LOCAL_ARTIFACT_CHECKER_PRODUCER)
        self._source_of_truth_id = source_of_truth_id_for(artifact.real_path)

    @property
    def condition_binding(self) -> str:
        return self._binding

    def _holds(self, data: bytes) -> tuple[bool, str]:
        """Evaluate the bound predicate over the bytes; ``(holds, fixed_note)``."""
        source = self._condition.observable_source
        pred = self._condition.predicate
        document: Any = None
        parsed = True
        try:
            document = json.loads(
                data.decode("utf-8"),
                parse_constant=_reject_constant,
                object_pairs_hook=_reject_duplicate_keys,
            )
        except (UnicodeDecodeError, ValueError, RecursionError):
            parsed = False
        if source == JSON_VALIDITY_SOURCE:
            if pred.operator != "exists":
                raise _UnsupportedBindingError(pred.operator)
            return parsed, "artifact is valid JSON" if parsed else "artifact is not valid JSON"
        if not source.startswith(SOURCE_PREFIX + "/"):
            raise _UnsupportedBindingError(source)
        tokens = parse_pointer(source[len(SOURCE_PREFIX) :])
        if not parsed:
            # Not observable: never an (authoritative) negative, so not_exists cannot
            # look satisfied or violated. Becomes a checker_error -> INCONCLUSIVE.
            raise _UnobservableArtifactError(pred.operator)
        found, value = resolve_pointer(document, tokens)
        holds = evaluate_pointer_predicate(pred.operator, pred.expected, found, value)
        return holds, "predicate holds" if holds else "predicate does not hold"

    def check(self, *, execution_id: str, window_start: datetime, window_ms: int) -> Observation:
        """Take one read of the artifact, persist and return the Observation."""
        expiry = self._clock.window_expiry(window_start, window_ms)
        capture_ts = self._clock.now()
        checked_at = capture_ts.isoformat()
        data = self._artifact.read()  # InputRejectedError propagates: no observation

        snapshot_id: str | None = None
        obs_type: ObservationType
        try:
            holds, note = self._holds(data)
        except Exception as exc:  # noqa: BLE001 - evaluation failure is a checker_error
            obs_type = "checker_error"
            payload: dict = {
                "error": type(exc).__name__,
                "note": (
                    "artifact is not valid JSON; the pointer cannot be observed"
                    if isinstance(exc, _UnobservableArtifactError)
                    else "artifact evaluation could not complete"
                ),
                "source": LOCAL_ARTIFACT_CHECKER_SOURCE,
                "checked_at": checked_at,
            }
        else:
            snapshot_id = snapshot_id_for(data)
            if holds:
                obs_type = "positive"
            elif capture_ts >= expiry:
                obs_type = "authoritative_negative"
            else:
                obs_type = "provisional_negative"
            payload = {
                "present": holds,
                "note": note,
                "source": LOCAL_ARTIFACT_CHECKER_SOURCE,
                "checked_at": checked_at,
            }

        obs = Observation(
            execution_id=execution_id,
            condition_id=self._condition.id,
            source=LOCAL_ARTIFACT_CHECKER_SOURCE,
            observation_type=obs_type,
            capture_ts=capture_ts,
            ingestion_seq=0,  # re-stamped atomically by the repository insert
            ingestion_ts=capture_ts,
            audit_ts=datetime.now(UTC),
            classification="Recorded_Fact",
            is_fixture=None,  # derived from the server-controlled execution row
            payload=payload,
        )
        if snapshot_id is None:
            return self._repo.insert_observation(obs)
        return self._writer.insert_checker_observation(
            obs,
            source_of_truth_id=self._source_of_truth_id,
            snapshot_id=snapshot_id,
            condition_binding=self._binding,
        )


__all__ = ["LocalArtifactChecker", "snapshot_id_for", "source_of_truth_id_for"]
