"""Fault_Lab (isolated, deterministic demonstration scenarios).

Task 9.1 provides the per-run isolated report DB lifecycle (:mod:`report_db`)
and the swappable agent boundary with a deterministic, LLM-free simulated agent
(:mod:`agent`). The seeded fault execution (9.2), independent committed-read
checker (9.3), and buggy/corrected Phantom_Success scenario (9.4) are
implemented in later tasks.
"""

from hauntgraph.faultlab.agent import (
    AgentResult,
    SimulatedAgent,
    TaskDefinition,
    Tool,
    ToolCallingAgent,
    ToolRegistry,
)
from hauntgraph.faultlab.report_db import (
    RunReportDB,
    report_db_path,
    reports_root,
)

__all__ = [
    "AgentResult",
    "RunReportDB",
    "SimulatedAgent",
    "TaskDefinition",
    "Tool",
    "ToolCallingAgent",
    "ToolRegistry",
    "report_db_path",
    "reports_root",
]
