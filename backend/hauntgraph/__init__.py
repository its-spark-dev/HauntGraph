"""HauntGraph: evidence-driven outcome verification for AI agents and workflows.

This is the top-level package for the HauntGraph backend. It investigates the
gap between a *Reported Success* (what an Execution claims about itself) and a
*Verified Outcome* (what HauntGraph can independently observe and check against
a declared Outcome_Contract).

This task (1.1) establishes the package skeleton only. Sub-packages are empty
stubs; engine, fault-lab, and API logic are implemented in later tasks.
"""

from __future__ import annotations

__all__ = ["__version__"]

#: Package version. Kept as a single source of truth so the smoke test can
#: assert a trivial, stable invariant about the installed package.
__version__ = "0.1.0"
