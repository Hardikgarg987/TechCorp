"""
contract_agent.py — LangGraph node: SLA validation, entitlements, contract review.
"""
from __future__ import annotations
import asyncio
import logging
import re
from datetime import datetime, timezone, timedelta

from agents.base_agent import BaseNode, GraphState
from tools.contract_tools import CONTRACT_TOOLS

logger = logging.getLogger(__name__)

SLA_KEYWORDS = ["sla", "contract", "violation", "waiting", "days", "hours", "response time", "guarantee"]


class ContractNode(BaseNode):

    def __init__(self):
        super().__init__("ContractAgent")

    def __call__(self, state: GraphState) -> dict:
        return asyncio.run(self._run(state))

    async def _run(self, state: GraphState) -> dict:
        query = state.get("query", "")
        account_data = state.get("account_data", {})
        findings, new_conflicts, new_data = [], [], {}

        # Get contract_id from account data in shared state
        contract_id = account_data.get("profile", {}).get("contract_id")
        if not contract_id:
            findings.append("[ContractAgent] No contract_id in state — skipped.")
            return {
                "findings": findings,
                "contract_data": {},
                "completed_agents": ["ContractAgent"],
            }

        # 1. Lookup contract
        r = await CONTRACT_TOOLS["lookup_contract"].call(contract_id=contract_id)
        if r.success:
            new_data["contract"] = r.data
            sla = r.data["sla"]
            findings.append(
                f"[ContractAgent] Contract {contract_id}: plan={r.data['plan']}, "
                f"SLA={sla['response_time_hours']}h, support={sla['support_tier']}"
            )

        # 2. Contract terms
        r2 = await CONTRACT_TOOLS["get_contract_terms"].call(contract_id=contract_id)
        if r2.success:
            new_data["terms"] = r2.data
            if r2.data.get("custom_terms"):
                findings.append(f"[ContractAgent] Custom terms: {r2.data['custom_terms']}")

        # 3. Entitlement vs account features
        r3 = await CONTRACT_TOOLS["get_included_features"].call(contract_id=contract_id)
        if r3.success:
            new_data["included_features"] = r3.data
            contract_features = r3.data.get("included_features", [])
            account_features = account_data.get("enabled_features", [])
            missing = [f for f in contract_features if f not in account_features]
            if missing:
                conflict = {
                    "source_a": "contract_entitlements",
                    "source_b": "account_enabled_features",
                    "description": f"Features in contract but not enabled on account: {missing}",
                }
                new_conflicts.append(conflict)
                findings.append(f"[ContractAgent] Entitlement gap: {missing} contracted but not enabled.")

        # 4. SLA compliance check
        query_lower = query.lower()
        if any(kw in query_lower for kw in SLA_KEYWORDS):
            issue_date = None
            days_match = re.search(r"(\d+)\s*days?", query_lower)
            hours_match = re.search(r"(\d+)\s*hours?", query_lower)
            if days_match:
                issue_date = (datetime.now(timezone.utc) - timedelta(days=int(days_match.group(1)))).isoformat()
            elif hours_match:
                issue_date = (datetime.now(timezone.utc) - timedelta(hours=int(hours_match.group(1)))).isoformat()

            if issue_date:
                r4 = await CONTRACT_TOOLS["validate_sla_compliance"].call(
                    contract_id=contract_id, issue_date=issue_date
                )
                if r4.success:
                    new_data["sla_compliance"] = r4.data
                    if r4.data.get("sla_violated"):
                        findings.append(
                            f"[ContractAgent] SLA VIOLATED: {r4.data['elapsed_hours']}h elapsed "
                            f"vs {r4.data['sla_response_hours']}h SLA. "
                            f"Overage: {r4.data['overage_hours']}h"
                        )
                    else:
                        findings.append(
                            f"[ContractAgent] SLA OK: {r4.data['elapsed_hours']}h elapsed, "
                            f"limit {r4.data['sla_response_hours']}h"
                        )

        summary_prompt = f"""You are the Contract Agent for TechCorp support.
Contract investigation: {new_data}

Write a concise 2-sentence summary: SLA terms, any violations, entitlement gaps, custom terms.
"""
        try:
            summary = self.call_llm(summary_prompt)
            findings.append(f"[ContractAgent] Summary: {summary}")
        except Exception as e:
            findings.append(f"[ContractAgent] LLM summary failed: {e}")

        logger.info("[ContractAgent] Completed")
        return {
            "findings": findings,
            "conflicts": new_conflicts,
            "contract_data": new_data,
            "completed_agents": ["ContractAgent"],
        }
