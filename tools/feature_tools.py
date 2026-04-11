"""
feature_tools.py — Mock feature matrix and documentation tools.
All data sourced from mock_data/features.json via config path.
"""
from __future__ import annotations
import json
import logging
from pathlib import Path

from config_loader import get
from tools.tool_base import BaseTool

logger = logging.getLogger(__name__)


def _load_features() -> dict:
    path = Path(__file__).parent.parent / get("mock_data.features_file")
    with open(path) as f:
        return json.load(f)


class GetFeatureMatrixTool(BaseTool):
    def __init__(self):
        super().__init__("get_feature_matrix")

    async def _execute(self) -> dict:
        data = _load_features()
        return {"plans": data["plans"]}


class GetFeatureDocumentationTool(BaseTool):
    def __init__(self):
        super().__init__("get_feature_documentation")

    async def _execute(self, feature_name: str) -> dict:
        data = _load_features()
        docs = data.get("feature_docs", {})
        if feature_name not in docs:
            return {
                "feature_name": feature_name,
                "description": "No dedicated documentation found for this feature.",
                "setup_steps": [],
                "known_issues": {},
            }
        return {"feature_name": feature_name, **docs[feature_name]}


class ValidateConfigurationTool(BaseTool):
    def __init__(self):
        super().__init__("validate_configuration")

    async def _execute(self, feature: str, customer_plan: str) -> dict:
        data = _load_features()
        plans = data["plans"]
        if customer_plan not in plans:
            raise ValueError(f"Unknown plan: '{customer_plan}'")
        feature_info = plans[customer_plan]["features"].get(feature)
        if not feature_info:
            return {
                "feature": feature,
                "plan": customer_plan,
                "included": False,
                "valid": False,
                "message": f"Feature '{feature}' does not exist in plan matrix.",
            }
        return {
            "feature": feature,
            "plan": customer_plan,
            "included": feature_info["included"],
            "limit": feature_info.get("limit"),
            "valid": feature_info["included"],
            "message": (
                "Feature is available on this plan."
                if feature_info["included"]
                else f"Feature '{feature}' is not included in the {customer_plan} plan."
            ),
        }


class CheckFeatureLimitsTool(BaseTool):
    def __init__(self):
        super().__init__("check_feature_limits")

    async def _execute(self, feature: str, plan: str) -> dict:
        data = _load_features()
        plans = data["plans"]
        if plan not in plans:
            raise ValueError(f"Unknown plan: '{plan}'")
        feature_info = plans[plan]["features"].get(feature)
        if not feature_info:
            return {"feature": feature, "plan": plan, "included": False, "limit": None}
        return {
            "feature": feature,
            "plan": plan,
            "included": feature_info["included"],
            "limit": feature_info.get("limit"),
        }


FEATURE_TOOLS: dict[str, BaseTool] = {
    "get_feature_matrix": GetFeatureMatrixTool(),
    "get_feature_documentation": GetFeatureDocumentationTool(),
    "validate_configuration": ValidateConfigurationTool(),
    "check_feature_limits": CheckFeatureLimitsTool(),
}
