"""Fault_Lab (isolated, deterministic demonstration scenarios).

Task 9.1 provides the per-run isolated report DB lifecycle (:mod:`report_db`)
and the swappable agent boundary with a deterministic, LLM-free simulated agent
(:mod:`agent`). Task 9.2 adds the seeded transient-fault persistence tool
(:mod:`fault`): a genuine ``BEGIN``/``INSERT``/``ROLLBACK`` persistence attempt
against the isolated report DB with one ToolInvocation recorded per attempt. The
independent committed-read checker (9.3) and buggy/corrected Phantom_Success
scenario (9.4) are implemented in later tasks.
"""

from hauntgraph.faultlab.agent import (
    AgentResult,
    SimulatedAgent,
    TaskDefinition,
    Tool,
    ToolCallingAgent,
    ToolRegistry,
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
    "PERSIST_TOOL_NAME",
    "AgentResult",
    "AttemptResult",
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
