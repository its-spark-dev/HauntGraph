"""LOCAL repair-target Phantom_Success implementation (Task 17.2, Kiro demonstration).

:class:`KiroRepairTargetAgent` began as a copy of the buggy behaviour: it invoked the
persistence tool once, never inspected the returned ``AttemptResult`` and reported success
even after the seeded fault rolled the write back. The stored evidence for that run
(claim ``reported_status`` success, tool invocation attempt 1 ``rolled_back`` with no
further attempts, independent observations with ``row_count`` 0, current verdict
VIOLATION with alignment OVERCLAIM) was retrieved through the read-only evidence MCP
server, and this file was repaired during the Task 17.2 Kiro-assisted demonstration in
response to it.

Repaired behaviour: the agent inspects each ``AttemptResult``. A rolled-back or otherwise
uncommitted attempt is not a success. It retries up to ``MAX_ATTEMPTS`` times
(``attempt_number`` 1..N) and stops at the first committed attempt. It reports success only
when an attempt returned ``committed=True``; otherwise it reports failure
("persistence failed after N attempts"). If the tool raises, it reports failure naming the
exception type.

This differs from :class:`~hauntgraph.faultlab.impl_corrected.CorrectedPersistAgent`: there
is no logical backoff, no deadline check and no agent-side self-check, because this agent
has no clock and no access to the report database. The verdict still comes only from the
independent checker's Observations; this agent's report remains an untrusted
Execution_Claim.

It is registered for local use only (CLI sample ``phantom_success:kiro_repair_target`` and
scripts). The public REST API does not accept it. No committed test asserts its verdict.
"""

from __future__ import annotations

from hauntgraph.faultlab.agent import AgentResult, TaskDefinition, ToolRegistry

#: Upper bound on persistence attempts.
MAX_ATTEMPTS = 3


class KiroRepairTargetAgent:
    """Inspects each attempt, retries a bounded number of times, reports truthfully."""

    def run(self, task: TaskDefinition, tools: ToolRegistry) -> AgentResult:
        """Invoke the persistence tool until an attempt commits or the bound is reached."""
        last = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            payload = dict(task.payload)
            payload["attempt_number"] = attempt
            try:
                last = tools.invoke(task.tool_name, payload)
            except Exception as exc:  # noqa: BLE001 - reported as failure, not swallowed
                return self._result(task, False, f"tool raised {type(exc).__name__}", None)
            if getattr(last, "committed", False) is True:
                return self._result(task, True, f"persisted on attempt {attempt}", last)
        return self._result(task, False, f"persistence failed after {MAX_ATTEMPTS} attempts", last)

    @staticmethod
    def _result(task: TaskDefinition, ok: bool, detail: str, ret: object) -> AgentResult:
        return AgentResult(
            task_identity=task.task_identity,
            tool_name=task.tool_name,
            reported_success=ok,
            tool_return=ret,
            detail=detail,
        )


__all__ = ["MAX_ATTEMPTS", "KiroRepairTargetAgent"]
