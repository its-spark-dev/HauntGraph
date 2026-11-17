"""Fault_Lab (isolated, deterministic demonstration scenarios).

Task 9.1 provides the per-run isolated report DB lifecycle (:mod:`report_db`)
and the swappable agent boundary with a deterministic, LLM-free simulated agent
(:mod:`agent`). Task 9.2 adds the seeded transient-fault persistence tool
(:mod:`fault`): a genuine ``BEGIN``/``INSERT``/``ROLLBACK`` persistence attempt
against the isolated report DB with one ToolInvocation recorded per attempt. Task
9.3 adds the independent committed-read checker (:mod:`checker`). The
buggy/corrected Phantom_Success scenario (9.4) is implemented in a later task.
"""

from hauntgraph.faultlab.agent import (
    AgentResult,
    SimulatedAgent,
    TaskDefinition,
    Tool,
    ToolCallingAgent,
    ToolRegistry,
)
from hauntgraph.faultlab.checker import (
    INDEPENDENT_CHECKER_SOURCE,
    IndependentChecker,
)
from hauntgraph.faultlab.fault import (
    PERSIST_TOOL_NAME,
    AttemptResult,
    InjectedTransientFault,
    SeededFaultPolicy,
    committed_report_count,
    execute_persistence_attempt,
    run_persistence_attempts,
)
from hauntgraph.faultlab.report_db import (
    RunReportDB,
    report_db_path,
    reports_root,
)

__all__ = [
    "INDEPENDENT_CHECKER_SOURCE",
    "PERSIST_TOOL_NAME",
    "AgentResult",
    "AttemptResult",
    "IndependentChecker",
    "InjectedTransientFault",
    "RunReportDB",
    "SeededFaultPolicy",
    "SimulatedAgent",
    "TaskDefinition",
    "Tool",
    "ToolCallingAgent",
    "ToolRegistry",
    "committed_report_count",
    "execute_persistence_attempt",
    "report_db_path",
    "reports_root",
    "run_persistence_attempts",
]
