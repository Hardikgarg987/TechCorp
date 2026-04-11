"""
account_tools.py — Mock account database tools.
All data sourced from mock_data/customers.json via config path.
"""
from __future__ import annotations
import json
import logging
from pathlib import Path

from config_loader import get
from tools.tool_base import BaseTool

logger = logging.getLogger(__name__)


def _load_customers() -> dict:
    path = Path(__file__).parent.parent / get("mock_data.customers_file")
    with open(path) as f:
        return json.load(f)


class LookupCustomerTool(BaseTool):
    def __init__(self):
        super().__init__("lookup_customer")

    async def _execute(self, customer_id: str) -> dict:
        customers = _load_customers()
        if customer_id not in customers:
            raise ValueError(f"Customer '{customer_id}' not found")
        c = customers[customer_id]
        return {
            "customer_id": c["customer_id"],
            "name": c["name"],
            "email": c["email"],
            "plan": c["plan"],
            "seats": c["seats"],
            "account_status": c["account_status"],
            "contract_id": c["contract_id"],
        }


class GetBillingHistoryTool(BaseTool):
    def __init__(self):
        super().__init__("get_billing_history")

    async def _execute(self, customer_id: str) -> dict:
        customers = _load_customers()
        if customer_id not in customers:
            raise ValueError(f"Customer '{customer_id}' not found")
        return {
            "customer_id": customer_id,
            "billing_history": customers[customer_id]["billing"],
        }


class CheckAccountStatusTool(BaseTool):
    def __init__(self):
        super().__init__("check_account_status")

    async def _execute(self, customer_id: str) -> dict:
        customers = _load_customers()
        if customer_id not in customers:
            raise ValueError(f"Customer '{customer_id}' not found")
        c = customers[customer_id]
        overdue = any(b["status"] == "overdue" for b in c["billing"])
        return {
            "customer_id": customer_id,
            "account_status": c["account_status"],
            "has_overdue_invoice": overdue,
            "plan": c["plan"],
        }


class ListEnabledFeaturesTool(BaseTool):
    def __init__(self):
        super().__init__("list_enabled_features")

    async def _execute(self, customer_id: str) -> dict:
        customers = _load_customers()
        if customer_id not in customers:
            raise ValueError(f"Customer '{customer_id}' not found")
        return {
            "customer_id": customer_id,
            "enabled_features": customers[customer_id]["enabled_features"],
        }


# Convenience registry — agents discover tools by name, not by import
ACCOUNT_TOOLS: dict[str, BaseTool] = {
    "lookup_customer": LookupCustomerTool(),
    "get_billing_history": GetBillingHistoryTool(),
    "check_account_status": CheckAccountStatusTool(),
    "list_enabled_features": ListEnabledFeaturesTool(),
}
