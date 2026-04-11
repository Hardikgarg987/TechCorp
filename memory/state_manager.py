"""
state_manager.py — Tracks investigation state across agent invocations.
Supports serialisation to JSON for results/ output.
"""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config_loader import get

logger = logging.getLogger(__name__)


@dataclass
class AgentInvocation:
    agent: str
    reason: str
    started_at: str
    completed_at: str | None = None
    result_summary: str | None = None
    tools_called: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class InvestigationState:
    query: str
    customer_id: str | None
    started_at: str
    completed_at: str | None = None
    outcome: str | None = None       # "resolved" | "escalated" | "failed"
    final_response: str | None = None
    escalation_ticket: str | None = None
    agent_invocations: list[AgentInvocation] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    total_latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


class StateManager:
    """Manages a single investigation lifecycle."""

    def __init__(self, query: str, customer_id: str | None = None):
        self.state = InvestigationState(
            query=query,
            customer_id=customer_id,
            started_at=_now(),
        )
        self._active_invocations: dict[str, AgentInvocation] = {}

    def agent_started(self, agent: str, reason: str) -> None:
        inv = AgentInvocation(agent=agent, reason=reason, started_at=_now())
        self._active_invocations[agent] = inv
        self.state.agent_invocations.append(inv)
        logger.debug(f"[StateManager] {agent} started — {reason}")

    def agent_tool_called(self, agent: str, tool_name: str) -> None:
        inv = self._active_invocations.get(agent)
        if inv:
            inv.tools_called.append(tool_name)

    def agent_completed(self, agent: str, result_summary: str) -> None:
        inv = self._active_invocations.get(agent)
        if inv:
            inv.completed_at = _now()
            inv.result_summary = result_summary
        logger.debug(f"[StateManager] {agent} completed — {result_summary}")

    def agent_failed(self, agent: str, error: str) -> None:
        inv = self._active_invocations.get(agent)
        if inv:
            inv.completed_at = _now()
            inv.error = error
        logger.warning(f"[StateManager] {agent} FAILED — {error}")

    def record_conflict(self, conflict: dict) -> None:
        self.state.conflicts.append(conflict)

    def finish(
        self,
        outcome: str,
        final_response: str,
        escalation_ticket: str | None = None,
    ) -> None:
        self.state.completed_at = _now()
        self.state.outcome = outcome
        self.state.final_response = final_response
        self.state.escalation_ticket = escalation_ticket
        if self.state.started_at and self.state.completed_at:
            start = datetime.fromisoformat(self.state.started_at)
            end = datetime.fromisoformat(self.state.completed_at)
            self.state.total_latency_ms = (end - start).total_seconds() * 1000

    def save(self, filename: str | None = None) -> Path:
        results_dir = Path(get("output.results_dir", "results"))
        results_dir.mkdir(parents=True, exist_ok=True)
        if not filename:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"investigation_{ts}.json"
        path = results_dir / filename
        path.write_text(self.state.to_json())
        logger.info(f"[StateManager] Saved to {path}")
        return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
