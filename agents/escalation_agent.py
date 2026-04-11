"""
escalation_agent.py — LangGraph node: escalation decision and ticket creation.
All rules from config.yaml — no hardcoded thresholds.
"""
from __future__ import annotations
import asyncio
import logging

from agents.base_agent import BaseNode, GraphState
from config_loader import get
from tools.escalation_tools import ESCALATION_TOOLS

logger = logging.getLogger(__name__)


class EscalationNode(BaseNode):

    def __init__(self):
        super().__init__("EscalationAgent")
        self._priority_rules: dict = get("escalation.priority_rules", {})

    def __call__(self, state: GraphState) -> dict:
        return asyncio.run(self._run(state))

    async def _run(self, state: GraphState) -> dict:
        query = state.get("query", "")
        findings = state.get("findings", [])
        conflicts = state.get("conflicts", [])
        decisions = state.get("decisions", [])

        should_escalate, issue_type, reason = self._evaluate(query, findings, conflicts, decisions)

        if not should_escalate:
            logger.info("[EscalationAgent] No escalation required")
            return {
                "findings": ["[EscalationAgent] No escalation required."],
                "decisions": [{"decision": "No escalation required", "made_by": "EscalationAgent", "reasoning": reason}],
                "escalation_data": {"escalated": False},
                "completed_agents": ["EscalationAgent"],
                "escalation_ticket": None,
            }

        priority = self._priority_rules.get(issue_type, self._priority_rules.get("general", "normal"))

        # Get routing
        r_route = await ESCALATION_TOOLS["get_escalation_routing"].call(issue_type=issue_type)
        team = r_route.data.get("assigned_team", "tier1-support") if r_route.success else "tier1-support"

        # Build ticket context
        ticket_context = {
            "customer_id": state.get("customer_id"),
            "query": query[:300],
            "conflicts_count": len(conflicts),
            "findings_count": len(findings),
        }

        # Create ticket
        r_ticket = await ESCALATION_TOOLS["create_escalation_ticket"].call(
            reason=reason, priority=priority, context=ticket_context
        )
        if not r_ticket.success:
            return {
                "findings": [f"[EscalationAgent] Ticket creation failed: {r_ticket.error}"],
                "completed_agents": ["EscalationAgent"],
            }

        ticket_id = r_ticket.data["ticket_id"]

        # Notify team
        await ESCALATION_TOOLS["notify_support_team"].call(ticket_id=ticket_id)

        # Log reason
        r_log = await ESCALATION_TOOLS["log_escalation_reason"].call(
            ticket_id=ticket_id, reason=reason
        )
        if not r_log.success:
            logger.warning(f"[EscalationAgent] log_escalation_reason failed (non-fatal): {r_log.error}")

        from monitoring.tracing_utils import log_escalation
        log_escalation(ticket_id, reason, priority)

        logger.info(f"[EscalationAgent] Escalated → {team} ticket {ticket_id}")
        return {
            "findings": [f"[EscalationAgent] Escalated to {team} (priority: {priority}). Ticket: {ticket_id}"],
            "decisions": [{"decision": f"Escalated — ticket {ticket_id}", "made_by": "EscalationAgent", "reasoning": reason}],
            "escalation_data": {"escalated": True, "ticket_id": ticket_id, "team": team, "priority": priority},
            "escalation_ticket": ticket_id,
            "completed_agents": ["EscalationAgent"],
        }

    def _evaluate(
        self,
        query: str,
        findings: list[str],
        conflicts: list[dict],
        decisions: list[dict],
    ) -> tuple[bool, str, str]:
        # Rule 1: SLA violation in findings
        for f in findings:
            if "SLA VIOLATED" in f:
                return True, "sla_violation", f"SLA violation confirmed: {f}"

        # Rule 2: Revenue impact
        query_lower = query.lower()
        for kw in get("escalation.revenue_keywords",
                      ["revenue", "losing money", "cost us", "lost revenue", "production down", "outage"]):
            if kw in query_lower:
                return True, "revenue_impact", f"Revenue impact keyword detected: '{kw}'"

        # Rule 3: Critical keywords
        for kw in get("escalation.critical_keywords",
                      ["critical", "production", "down", "broken", "emergency"]):
            if kw in query_lower:
                return True, "production_down", f"Critical keyword detected: '{kw}'"

        # Rule 4: Unresolved conflicts
        if conflicts:
            resolved_decisions = [d for d in decisions if "resolved" in d.get("decision", "").lower()]
            if not resolved_decisions:
                return True, "general", f"Unresolved conflict: {conflicts[0]['description']}"

        # Rule 5: Explicit escalation request
        for kw in ["escalate", "human", "manager", "supervisor"]:
            if kw in query_lower:
                return True, "general", "Customer requested human escalation."

        return False, "none", "No escalation triggers found."
