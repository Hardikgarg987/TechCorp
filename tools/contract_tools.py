"""
contract_tools.py — Mock contract database tools.
All data sourced from mock_data/contracts.json via config path.
"""
from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from config_loader import get
from tools.tool_base import BaseTool

logger = logging.getLogger(__name__)


def _load_contracts() -> dict:
    path = Path(__file__).parent.parent / get("mock_data.contracts_file")
    with open(path) as f:
        return json.load(f)


class LookupContractTool(BaseTool):
    def __init__(self):
        super().__init__("lookup_contract")

    async def _execute(self, contract_id: str) -> dict:
        contracts = _load_contracts()
        if contract_id not in contracts:
            raise ValueError(f"Contract '{contract_id}' not found")
        c = contracts[contract_id]
        return {
            "contract_id": c["contract_id"],
            "customer_id": c["customer_id"],
            "plan": c["plan"],
            "start_date": c["start_date"],
            "end_date": c["end_date"],
            "sla": c["sla"],
            "custom_terms": c.get("custom_terms", []),
            "special_agreements": c.get("special_agreements", []),
        }


class GetContractTermsTool(BaseTool):
    def __init__(self):
        super().__init__("get_contract_terms")

    async def _execute(self, contract_id: str) -> dict:
        contracts = _load_contracts()
        if contract_id not in contracts:
            raise ValueError(f"Contract '{contract_id}' not found")
        c = contracts[contract_id]
        return {
            "contract_id": contract_id,
            "sla_response_hours": c["sla"]["response_time_hours"],
            "sla_uptime_percent": c["sla"]["uptime_guarantee_percent"],
            "support_tier": c["sla"]["support_tier"],
            "custom_terms": c.get("custom_terms", []),
            "special_agreements": c.get("special_agreements", []),
        }


class ValidateSlaComplianceTool(BaseTool):
    def __init__(self):
        super().__init__("validate_sla_compliance")

    async def _execute(self, contract_id: str, issue_date: str) -> dict:
        contracts = _load_contracts()
        if contract_id not in contracts:
            raise ValueError(f"Contract '{contract_id}' not found")

        c = contracts[contract_id]
        sla_hours = c["sla"]["response_time_hours"]

        issue_dt = datetime.fromisoformat(issue_date)
        if issue_dt.tzinfo is None:
            issue_dt = issue_dt.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        elapsed_hours = (now - issue_dt).total_seconds() / 3600

        violated = elapsed_hours > sla_hours
        overage_hours = max(0, elapsed_hours - sla_hours)

        return {
            "contract_id": contract_id,
            "sla_response_hours": sla_hours,
            "elapsed_hours": round(elapsed_hours, 1),
            "sla_violated": violated,
            "overage_hours": round(overage_hours, 1),
            "custom_penalty_terms": c.get("custom_terms", []),
        }


class GetIncludedFeaturesTool(BaseTool):
    def __init__(self):
        super().__init__("get_included_features")

    async def _execute(self, contract_id: str) -> dict:
        contracts = _load_contracts()
        if contract_id not in contracts:
            raise ValueError(f"Contract '{contract_id}' not found")
        c = contracts[contract_id]
        return {
            "contract_id": contract_id,
            "plan": c["plan"],
            "included_features": c["included_features"],
        }


CONTRACT_TOOLS: dict[str, BaseTool] = {
    "lookup_contract": LookupContractTool(),
    "get_contract_terms": GetContractTermsTool(),
    "validate_sla_compliance": ValidateSlaComplianceTool(),
    "get_included_features": GetIncludedFeaturesTool(),
}
