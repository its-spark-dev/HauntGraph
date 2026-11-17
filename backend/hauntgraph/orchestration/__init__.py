"""End-to-end orchestration (Task 10.1).

``phantom_success_slice`` is deliberately NOT imported here so that
``python -m hauntgraph.orchestration.phantom_success_slice`` runs it cleanly.
"""

from hauntgraph.orchestration.results import SCHEMA_VERSION, SliceResult

__all__ = ["SCHEMA_VERSION", "SliceResult"]
