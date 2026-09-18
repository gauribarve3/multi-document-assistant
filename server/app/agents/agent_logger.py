"""
Unified audit trail logger for all agent actions.
Each agent call logs: agent name, action, input summary, output summary,
reasoning, timestamps, and duration. Stored in-memory per request and
returned to the frontend as part of the OrchestratedResponse.
"""

import time
from datetime import datetime, timezone
from typing import Callable, List, Optional


class AgentLog:
    """Single log entry for one agent action."""

    def __init__(
        self,
        agent_name: str,
        action: str,
        input_summary: str,
        output_summary: str,
        reasoning: str = "",
        duration_ms: float = 0.0,
    ):
        self.agent_name = agent_name
        self.action = action
        self.input_summary = input_summary
        self.output_summary = output_summary
        self.reasoning = reasoning
        self.duration_ms = duration_ms
        self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return {
            "agent_name": self.agent_name,
            "action": self.action,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "reasoning": self.reasoning,
            "duration_ms": round(self.duration_ms, 2),
            "timestamp": self.timestamp,
        }


class AgentAuditTrail:
    """
    Per-request audit trail that accumulates logs from every agent.
    An optional `on_log` callback fires synchronously as each entry is added,
    which the streaming chat endpoint uses to push live pipeline-stage
    progress to the client while the (still fully synchronous) pipeline runs.
    """

    def __init__(self, on_log: Optional[Callable[[dict], None]] = None):
        self._logs: List[AgentLog] = []
        self._on_log = on_log

    def log(
        self,
        agent_name: str,
        action: str,
        input_summary: str,
        output_summary: str,
        reasoning: str = "",
        duration_ms: float = 0.0,
    ) -> None:
        entry = AgentLog(
            agent_name=agent_name,
            action=action,
            input_summary=input_summary,
            output_summary=output_summary,
            reasoning=reasoning,
            duration_ms=duration_ms,
        )
        self._logs.append(entry)
        if self._on_log:
            try:
                self._on_log(entry.to_dict())
            except Exception:
                pass

    def get_logs(self) -> List[dict]:
        return [log.to_dict() for log in self._logs]


class AgentTimer:
    """Context manager to measure agent execution time."""

    def __init__(self):
        self.start: float = 0.0
        self.elapsed_ms: float = 0.0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.elapsed_ms = (time.perf_counter() - self.start) * 1000.0
