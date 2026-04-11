"""
feature_agent.py — LangGraph node: feature availability, docs, conflict detection.
"""
from __future__ import annotations
import asyncio
import logging

from agents.base_agent import BaseNode, GraphState
from tools.feature_tools import FEATURE_TOOLS

logger = logging.getLogger(__name__)

FEATURE_KEYWORDS: dict[str, str] = {
    "dark mode": "dark_mode",
    "api": "api_access",
    "webhook": "webhooks",
    "sso": "sso",
    "report": "custom_reports",
    "analytic": "advanced_analytics",
    "csv": "csv_export",
    "integration": "custom_integrations",
}


class FeatureNode(BaseNode):

    def __init__(self):
        super().__init__("FeatureAgent")

    def __call__(self, state: GraphState) -> dict:
        return asyncio.run(self._run(state))

    async def _run(self, state: GraphState) -> dict:
        query = state.get("query", "").lower()
        account_data = state.get("account_data", {})
        customer_plan = account_data.get("profile", {}).get("plan")
        findings, new_conflicts, new_data = [], [], {}

        relevant_features = [v for k, v in FEATURE_KEYWORDS.items() if k in query]

        # Feature matrix
        r = await FEATURE_TOOLS["get_feature_matrix"].call()
        if r.success:
            new_data["matrix"] = r.data

        for feature in relevant_features:
            # Docs
            r_doc = await FEATURE_TOOLS["get_feature_documentation"].call(feature_name=feature)
            if r_doc.success:
                new_data[f"docs_{feature}"] = r_doc.data
                known_issues = r_doc.data.get("known_issues", {})
                for issue_key, issue_desc in known_issues.items():
                    new_conflicts.append({
                        "source_a": "documentation",
                        "source_b": "feature_matrix",
                        "description": issue_desc,
                    })
                    findings.append(f"[FeatureAgent] CONFLICT: {issue_desc}")

            # Validate against plan
            if customer_plan:
                r_val = await FEATURE_TOOLS["validate_configuration"].call(
                    feature=feature, customer_plan=customer_plan
                )
                if r_val.success:
                    new_data[f"config_{feature}"] = r_val.data
                    if not r_val.data["valid"]:
                        findings.append(
                            f"[FeatureAgent] Feature '{feature}' NOT available on {customer_plan} plan."
                        )

                r_lim = await FEATURE_TOOLS["check_feature_limits"].call(
                    feature=feature, plan=customer_plan
                )
                if r_lim.success:
                    limit = r_lim.data.get("limit")
                    findings.append(
                        f"[FeatureAgent] Feature '{feature}' on {customer_plan}: limit={limit}"
                    )

        if not relevant_features:
            findings.append("[FeatureAgent] No specific features identified — returning full matrix.")

        summary_prompt = f"""You are the Feature Agent for TechCorp support.
Feature investigation results: {new_data}
Conflicts found: {new_conflicts}

Write a concise 2-sentence factual summary of feature availability, limits, and any conflicts.
"""
        try:
            summary = self.call_llm(summary_prompt)
            findings.append(f"[FeatureAgent] Summary: {summary}")
        except Exception as e:
            findings.append(f"[FeatureAgent] LLM summary failed: {e}")

        logger.info("[FeatureAgent] Completed")
        return {
            "findings": findings,
            "conflicts": new_conflicts,
            "feature_data": new_data,
            "completed_agents": ["FeatureAgent"],
        }
