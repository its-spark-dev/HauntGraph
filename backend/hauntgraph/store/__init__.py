"""Evidence_Store (SQLite schema and repository layer).

Exposes the Task 3.1 schema helpers and the Task 3.2 repository layer. The
schema module owns table/index DDL and FK-enforced connection helpers; the
repository module adds insert + read-back, the globally monotonic
``ingestion_seq`` marker, logical ``ingestion_ts`` stamping from an injected
Virtual_Clock, and insert-only ``run_manifest`` enforcement.
"""

from __future__ import annotations

from hauntgraph.store.repository import EvidenceRepository, ManifestAlreadyExistsError
from hauntgraph.store.schema import (
    SCHEMA_SQL,
    connect,
    connect_memory,
    create_schema,
    enable_foreign_keys,
)

__all__ = [
    "SCHEMA_SQL",
    "EvidenceRepository",
    "ManifestAlreadyExistsError",
    "connect",
    "connect_memory",
    "create_schema",
    "enable_foreign_keys",
]
