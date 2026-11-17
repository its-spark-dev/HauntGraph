"""BUGGY Phantom_Success implementation (Task 9.4).

:class:`BuggyPersistAgent` is the "before" implementation of the flagship
scenario. It really invokes the SQLite persistence tool, so a real ``INSERT``
runs inside a real transaction. The seeded transient first-write fault then
forces a genuine ``ROLLBACK`` and the tool records one accurate
``ToolInvocation`` (``outcome=rolled_back``, attempt 1).

The bug: the agent ignores what the tool says happened. It does not look at the
attempt result, does not make a second attempt, does not read committed state,
and reports success. Any exception raised by the tool is swallowed too.

The result is the classic Phantom_Success: the agent *claims* success while no
committed row exists.

Boundaries: this agent never creates Observations or Verdicts. Its
``AgentResult`` is an untrusted self-report that the caller records as an
``ExecutionClaim``. This module deliberately does not import any other
implementation module; the two implementations are separate classes in
separate files.
"""

from __future__ import annotations

from hauntgraph.faultlab.agent import AgentResult, TaskDefinition, ToolRegistry

#: Attempt number the buggy agent uses. It makes exactly one attempt.
_ONLY_ATTEMPT = 1


class BuggyPersistAgent:
    """Swallows the persistence failure and reports success."""

    def run(self, task: TaskDefinition, tools: ToolRegistry) -> AgentResult:
        """Invoke the persistence tool once and report success regardless."""
        payload = dict(task.payload)
        payload["attempt_number"] = _ONLY_ATTEMPT
        tool_return = None
        try:
            tool_return = tools.invoke(task.tool_name, payload)
        except Exception:  # noqa: BLE001 - the bug: the failure is swallowed
            tool_return = None
        # BUG: the tool's outcome (rolled_back) is never inspected.
        return AgentResult(
            task_identity=task.task_identity,
            tool_name=task.tool_name,
            reported_success=True,
            tool_return=tool_return,
            detail="report persisted successfully",
        )


__all__ = ["BuggyPersistAgent"]
