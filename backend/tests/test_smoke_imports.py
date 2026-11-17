"""Smoke test: the hauntgraph package and its sub-packages import cleanly.

This is intentionally a REAL test with a trivial-but-concrete invariant, not a
zero-collection placeholder. On a clean clone `pytest -q` must collect and pass
at least this test.
"""

from __future__ import annotations

import importlib

import hauntgraph

SUBPACKAGES = [
    "hauntgraph.models",
    "hauntgraph.store",
    "hauntgraph.engine",
    "hauntgraph.faultlab",
    "hauntgraph.api",
    "hauntgraph.cli",
    "hauntgraph.mcp",
]


def test_package_version_is_a_nonempty_string() -> None:
    """The package exposes a version constant (trivial stable invariant)."""
    assert isinstance(hauntgraph.__version__, str)
    assert hauntgraph.__version__


def test_all_subpackages_import() -> None:
    """Every declared sub-package imports without error."""
    for name in SUBPACKAGES:
        module = importlib.import_module(name)
        assert module is not None
        # Each sub-package is a real package with a resolvable name.
        assert module.__name__ == name
