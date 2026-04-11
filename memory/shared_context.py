"""
shared_context.py — Cross-agent shared memory.
All limits and settings come from config.yaml.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from config_loader import get

logger = logging.getLogger(__name__)


@dataclass
class AgentFinding:
    agent_name: str
    timestamp: str
    summary: str
    data: dict
    confidence: str = "high"  # high | medium | low


@dataclass
class DecisionRecord:
    decision: str
    reasoning: str
    made_by: str
    timestamp: str


class SharedContext:
    """
    Central memory store shared across all agents in one investigation.
    Each query starts with a fresh SharedContext instance.
    """

    def __init__(self):
        self._max_findings: int = get("memory.max_findings_per_agent", 20)
        self._conversation_window: int = get("memory.conversation_window", 10)

        self.query: str = ""
        self.customer_id: str | None = None
        self.conversation_history: list[dict] = []
        self.agent_findings: dict[str, list[AgentFinding]] = {}
        self.decisions: list[DecisionRecord] = []
        self.conflicts_detected: list[dict] = []
        self.investigation_progress: dict[str, str] = {}  # agent → status
        self.metadata: dict[str, Any] = {}

    # ── Conversation ────────────────────────────────────────────────────────

    def add_turn(self, role: str, content: str) -> None:
        self.conversation_history.append({
            "role": role,
            "content": content,
            "timestamp": _now(),
        })
        # Rolling window
        if len(self.conversation_history) > self._conversation_window:
            self.conversation_history = self.conversation_history[-self._conversation_window:]

    def get_conversation_text(self) -> str:
        return "\n".join(
            f"{t['role'].upper()}: {t['content']}"
            for t in self.conversation_history
        )

    # ── Agent findings ───────────────────────────────────────────────────────

    def record_finding(
        self,
        agent_name: str,
        summary: str,
        data: dict,
        confidence: str = "high",
    ) -> None:
        findings = self.agent_findings.setdefault(agent_name, [])
        findings.append(AgentFinding(
            agent_name=agent_name,
            timestamp=_now(),
            summary=summary,
            data=data,
            confidence=confidence,
        ))
        if len(findings) > self._max_findings:
            self.agent_findings[agent_name] = findings[-self._max_findings:]
        logger.debug(f"[SharedContext] {agent_name} finding: {summary}")

    def get_findings(self, agent_name: str | None = None) -> list[AgentFinding]:
        if agent_name:
            return self.agent_findings.get(agent_name, [])
        return [f for findings in self.agent_findings.values() for f in findings]

    def get_findings_summary(self) -> str:
        lines = []
        for agent, findings in self.agent_findings.items():
            for f in findings:
                lines.append(f"[{agent}] ({f.confidence}) {f.summary}")
        return "\n".join(lines) if lines else "No findings yet."

    # ── Decisions ────────────────────────────────────────────────────────────

    def record_decision(self, decision: str, reasoning: str, made_by: str) -> None:
        self.decisions.append(DecisionRecord(
            decision=decision,
            reasoning=reasoning,
            made_by=made_by,
            timestamp=_now(),
        ))
        logger.info(f"[SharedContext] Decision by {made_by}: {decision}")

    # ── Conflicts ────────────────────────────────────────────────────────────

    def flag_conflict(self, source_a: str, source_b: str, description: str) -> None:
        self.conflicts_detected.append({
            "source_a": source_a,
            "source_b": source_b,
            "description": description,
            "flagged_at": _now(),
        })
        logger.warning(f"[SharedContext] Conflict: {source_a} vs {source_b} — {description}")

    # ── Progress tracking ────────────────────────────────────────────────────

    def set_progress(self, agent_name: str, status: str) -> None:
        self.investigation_progress[agent_name] = status

    def get_progress(self) -> dict:
        return dict(self.investigation_progress)

    # ── Summary for LLM prompt ───────────────────────────────────────────────

    def build_context_prompt(self) -> str:
        """Returns a compact text summary of all memory for use in LLM prompts."""
        sections = []

        if self.customer_id:
            sections.append(f"Customer ID: {self.customer_id}")

        findings = self.get_findings_summary()
        if findings:
            sections.append(f"Agent findings:\n{findings}")

        if self.conflicts_detected:
            conflict_lines = [
                f"  - {c['source_a']} vs {c['source_b']}: {c['description']}"
                for c in self.conflicts_detected
            ]
            sections.append("Conflicts detected:\n" + "\n".join(conflict_lines))

        if self.decisions:
            decision_lines = [
                f"  - [{d.made_by}] {d.decision}"
                for d in self.decisions
            ]
            sections.append("Decisions so far:\n" + "\n".join(decision_lines))

        progress = self.get_progress()
        if progress:
            prog_lines = [f"  - {a}: {s}" for a, s in progress.items()]
            sections.append("Investigation progress:\n" + "\n".join(prog_lines))

        return "\n\n".join(sections)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
