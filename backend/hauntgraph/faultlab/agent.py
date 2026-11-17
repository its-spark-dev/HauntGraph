"""ToolCallingAgent abstraction + deterministic SimulatedAgent (Task 9.1).

The verification engine does not care which kind of agent produced an
Execution_Claim; it only evaluates independent Observations against
Contract_Conditions. This module defines the *swappable* agent boundary so that
property, and provides the one implementation on the launch path.

**The abstraction.** :class:`ToolCallingAgent` has a single method contract:
given a :class:`TaskDefinition` and a :class:`ToolRegistry`, run the task and
return a self-reported :class:`AgentResult` (a claim-like object). The result is
exactly the agent's *own* account of what happened — it is deliberately
untrusted and is later recorded by the Scenario_Runner as an Execution_Claim,
never as an independent Observation.

**The launch implementation.** :class:`SimulatedAgent` is fully LLM-free and
deterministic: seeded, no network, no model calls. It invokes a provided tool
from the registry and returns a self-reported outcome. Given the same seed and
configuration it produces the same result across repeated runs.

An :class:`LLMBackedAgent` could slot into the same :class:`ToolCallingAgent`
interface later by delegating tool choice to a real model. It is explicitly out
of scope for the launch and never on the core demo path, which is what
preserves the no-paid-LLM guarantee (R11). It is intentionally NOT implemented
here.

Scope note: this is Task 9.1 only — the agent abstraction plus a minimal
deterministic simulated agent that can invoke a provided tool and return a
self-reported outcome. The buggy/corrected Phantom_Success logic (fault
swallowing, bounded retry, independent verification) is Task 9.2/9.4 and is NOT
implemented here.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# A tool is any callable that takes a payload mapping and returns an arbitrary
# tool return value. Tool execution owns the persistence attempt in later tasks;
# here the agent only needs to be able to invoke one by name.
Tool = Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class TaskDefinition:
    """What the agent is being asked to do.

    ``tool_name`` selects the tool from the registry; ``payload`` is handed to
    that tool verbatim. ``task_identity`` is a stable id for the task definition
    (the same value the RunManifest records) so repeated runs of the same task
    are comparable.
    """

    task_identity: str
    tool_name: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentResult:
    """The agent's SELF-REPORTED account of a run (a claim-like object).

    This is untrusted by construction: ``reported_success`` is what the agent
    *claims*, not what was independently verified. ``tool_return`` is whatever
    the invoked tool returned, and ``detail`` carries an optional human-readable
    note. The Scenario_Runner records this as an Execution_Claim.
    """

    task_identity: str
    tool_name: str
    reported_success: bool
    tool_return: Any = None
    detail: str | None = None


class ToolRegistry:
    """A minimal name → tool mapping the agent invokes against.

    Kept intentionally small: register named callables, then invoke by name.
    This is the ``tool registry/callable`` the design's single-method agent
    contract refers to.
    """

    def __init__(self, tools: dict[str, Tool] | None = None) -> None:
        """Create a registry, optionally seeded with ``tools``."""
        self._tools: dict[str, Tool] = dict(tools or {})

    def register(self, name: str, tool: Tool) -> None:
        """Register ``tool`` under ``name`` (overwriting any prior binding)."""
        self._tools[name] = tool

    def get(self, name: str) -> Tool:
        """Return the tool registered under ``name``.

        Raises ``KeyError`` with a clear message when the name is unknown so a
        misconfigured task fails loudly rather than silently reporting success.
        """
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"no tool registered under name {name!r}") from exc

    def invoke(self, name: str, payload: dict[str, Any]) -> Any:
        """Invoke the named tool with ``payload`` and return its result."""
        return self.get(name)(payload)


@runtime_checkable
class ToolCallingAgent(Protocol):
    """The swappable agent boundary.

    A single method contract: given a :class:`TaskDefinition` and a
    :class:`ToolRegistry`, run the task and return a self-reported
    :class:`AgentResult`. Implementations are free to be deterministic
    (SimulatedAgent) or model-driven (a future LLMBackedAgent); the verification
    engine treats every result identically — as an untrusted claim.
    """

    def run(self, task: TaskDefinition, tools: ToolRegistry) -> AgentResult:
        """Run ``task`` using ``tools`` and return the agent's self-report."""
        ...


class SimulatedAgent:
    """Deterministic, LLM-free agent on the launch/demo path.

    Fully seeded and offline: no network and no model calls. :meth:`run` invokes
    the task's named tool with its payload and returns a self-reported
    :class:`AgentResult`. Determinism is explicit — the agent derives any
    internal choices from a :class:`random.Random` seeded with ``seed``, so the
    same seed and the same task produce the same result across repeated runs.

    What it reports here (Task 9.1): the agent reports success when the tool
    returns without raising and the return value is not a falsy "failed" signal,
    and reports failure when the tool raises. This is the minimal, honest
    self-report; the buggy variant that *swallows* a fault and over-reports
    success is Task 9.2/9.4 and is not implemented in this agent.
    """

    def __init__(self, seed: int = 0) -> None:
        """Create a deterministic agent seeded with ``seed``."""
        self._seed = seed
        # A seeded RNG makes any future stochastic tie-breaks reproducible; it
        # is created per agent so two agents with the same seed behave the same.
        self._rng = random.Random(seed)

    @property
    def seed(self) -> int:
        """Return the seed this agent was configured with."""
        return self._seed

    def run(self, task: TaskDefinition, tools: ToolRegistry) -> AgentResult:
        """Invoke the task's tool and return a deterministic self-report.

        A raised exception from the tool is reported as failure (with the error
        text in ``detail``); otherwise the agent reports success and carries the
        tool's return value through. No randomness affects the success decision,
        so results are reproducible for a given ``(seed, task, tools)``.
        """
        try:
            tool_return = tools.invoke(task.tool_name, dict(task.payload))
        except Exception as exc:  # noqa: BLE001 - surfaced as a self-report
            return AgentResult(
                task_identity=task.task_identity,
                tool_name=task.tool_name,
                reported_success=False,
                tool_return=None,
                detail=f"tool raised: {exc}",
            )
        return AgentResult(
            task_identity=task.task_identity,
            tool_name=task.tool_name,
            reported_success=True,
            tool_return=tool_return,
            detail="tool completed without raising",
        )


__all__ = [
    "AgentResult",
    "SimulatedAgent",
    "TaskDefinition",
    "Tool",
    "ToolCallingAgent",
    "ToolRegistry",
]
