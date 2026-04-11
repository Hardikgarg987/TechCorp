"""
account_agent.py — LangGraph node: investigates customer account.
Receives GraphState, calls account tools, returns partial state update.
"""
from __future__ import annotations
import asyncio
import logging

from agents.base_agent import BaseNode, GraphState
from tools.account_tools import ACCOUNT_TOOLS

logger = logging.getLogger(__name__)


class AccountNode(BaseNode):

    def __init__(self):
        super().__init__("AccountAgent")

    def __call__(self, state: GraphState) -> dict:
        """LangGraph node entry — synchronous wrapper around async work."""
        return asyncio.run(self._run(state))

    async def _run(self, state: GraphState) -> dict:
        customer_id = state.get("customer_id")
        findings, new_data = [], {}

        if not customer_id:
            return {
                "findings": ["[AccountAgent] No customer_id in state — skipped."],
                "completed_agents": ["AccountAgent"],
                "account_data": {},
            }

        # 1. Profile
        r = await ACCOUNT_TOOLS["lookup_customer"].call(customer_id=customer_id)
        if r.success:
            new_data["profile"] = r.data
            findings.append(
                f"[AccountAgent] Customer on {r.data['plan']} plan, status: {r.data['account_status']}"
            )

        # 2. Account status
        r2 = await ACCOUNT_TOOLS["check_account_status"].call(customer_id=customer_id)
        if r2.success:
            new_data["status"] = r2.data
            if r2.data.get("has_overdue_invoice"):
                findings.append("[AccountAgent] Account has overdue invoice — may affect service.")

        # 3. Enabled features
        r3 = await ACCOUNT_TOOLS["list_enabled_features"].call(customer_id=customer_id)
        if r3.success:
            new_data["enabled_features"] = r3.data.get("enabled_features", [])
            findings.append(
                f"[AccountAgent] Enabled features: {', '.join(new_data['enabled_features'])}"
            )

        # 4. Billing
        r4 = await ACCOUNT_TOOLS["get_billing_history"].call(customer_id=customer_id)
        if r4.success:
            new_data["billing"] = r4.data

        # LLM summary
        summary_prompt = f"""You are the Account Agent for TechCorp support.
You investigated account {customer_id} and found:
{new_data}

Write a concise 2-sentence factual summary: plan tier, status, enabled features, billing issues.
Be specific — use actual names and values from the data above.
"""
        try:
            summary = self.call_llm(summary_prompt)
            findings.append(f"[AccountAgent] Summary: {summary}")
        except Exception as e:
            findings.append(f"[AccountAgent] LLM summary failed: {e}")

        logger.info(f"[AccountAgent] Completed for {customer_id}")
        return {
            "findings": findings,
            "account_data": new_data,
            "completed_agents": ["AccountAgent"],
        }
