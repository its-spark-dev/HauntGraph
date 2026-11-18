"""LOCAL repair-target Phantom_Success implementation (Task 17.2, Kiro demonstration).

:class:`KiroRepairTargetAgent` starts out with behaviour identical to
:class:`~hauntgraph.faultlab.impl_buggy.BuggyPersistAgent`: it invokes the persistence tool
once, never inspects the outcome, and reports success even after the seeded fault rolled the
write back. It exists as a separate file so that Kiro can repair THIS file during the
demonstration while the shipped buggy and corrected implementations stay untouched.

It is registered for local use only (CLI sample ``phantom_success:kiro_repair_target`` and
scripts). The public REST API does not accept it. No committed test asserts its verdict.
"""

from __future__ import annotations

from hauntgraph.faultlab.agent import AgentResult, TaskDefinition, ToolRegistry

#: Attempt number the agent uses. It makes exactly one attempt.
_ONLY_ATTEMPT = 1


class KiroRepairTargetAgent:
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


__all__ = ["KiroRepairTargetAgent"]
