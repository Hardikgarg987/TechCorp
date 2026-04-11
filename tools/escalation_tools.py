"""
escalation_tools.py — Mock escalation service tools.
Routing rules and priorities sourced from config.yaml.
"""
from __future__ import annotations
import logging
import uuid
from datetime import datetime, timezone

from config_loader import get
from tools.tool_base import BaseTool

logger = logging.getLogger(__name__)

# In-memory ticket store (simulates a ticketing DB for this session)
_TICKET_STORE: dict[str, dict] = {}


class CreateEscalationTicketTool(BaseTool):
    def __init__(self):
        super().__init__("create_escalation_ticket")

    async def _execute(self, reason: str, priority: str, context: dict) -> dict:
        ticket_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        routing_map: dict = get("escalation.routing", {})
        assigned_team = routing_map.get(priority, routing_map.get("normal", "tier1-support"))

        ticket = {
            "ticket_id": ticket_id,
            "reason": reason,
            "priority": priority,
            "assigned_team": assigned_team,
            "context": context,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "open",
        }
        _TICKET_STORE[ticket_id] = ticket
        logger.info(f"[EscalationTools] Ticket created: {ticket_id} → {assigned_team}")
        return ticket


class GetEscalationRoutingTool(BaseTool):
    def __init__(self):
        super().__init__("get_escalation_routing")

    async def _execute(self, issue_type: str) -> dict:
        priority_rules: dict = get("escalation.priority_rules", {})
        routing_map: dict = get("escalation.routing", {})
        priority = priority_rules.get(issue_type, priority_rules.get("general", "normal"))
        team = routing_map.get(priority, "tier1-support")
        return {
            "issue_type": issue_type,
            "priority": priority,
            "assigned_team": team,
            "routing_map": routing_map,
        }


class NotifySupportTeamTool(BaseTool):
    def __init__(self):
        super().__init__("notify_support_team")

    async def _execute(self, ticket_id: str) -> dict:
        if ticket_id not in _TICKET_STORE:
            raise ValueError(f"Ticket '{ticket_id}' not found")
        ticket = _TICKET_STORE[ticket_id]
        # Simulate sending a notification
        notification = {
            "ticket_id": ticket_id,
            "team_notified": ticket["assigned_team"],
            "notification_sent_at": datetime.now(timezone.utc).isoformat(),
            "channel": "slack",
            "success": True,
        }
        logger.info(f"[EscalationTools] Notified {ticket['assigned_team']} for {ticket_id}")
        return notification


class LogEscalationReasonTool(BaseTool):
    def __init__(self):
        super().__init__("log_escalation_reason")

    async def _execute(self, ticket_id: str, reason: str) -> dict:
        if ticket_id not in _TICKET_STORE:
            raise ValueError(f"Ticket '{ticket_id}' not found")
        _TICKET_STORE[ticket_id]["detailed_reason"] = reason
        _TICKET_STORE[ticket_id]["reason_logged_at"] = datetime.now(timezone.utc).isoformat()
        return {
            "ticket_id": ticket_id,
            "reason_logged": True,
            "reason": reason,
        }


ESCALATION_TOOLS: dict[str, BaseTool] = {
    "create_escalation_ticket": CreateEscalationTicketTool(),
    "get_escalation_routing": GetEscalationRoutingTool(),
    "notify_support_team": NotifySupportTeamTool(),
    "log_escalation_reason": LogEscalationReasonTool(),
}
