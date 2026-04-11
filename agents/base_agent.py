"""
base_agent.py — Base for LangGraph-compatible agents.

In LangGraph, agents are NODES in a StateGraph.
Each node receives the shared GraphState, calls tools, updates state, and returns.
The LLM factory (get_llm) is unchanged — provider swap still via config.yaml only.
""" 
from __future__ import annotations
import json
import logging
import re
from typing import Any, TypedDict, Annotated
import operator

from config_loader import get

logger = logging.getLogger(__name__)


# ── LLM factory — provider from config, zero hardcoding ──────────────────────

def get_llm():
    """
    Returns the correct LangChain chat model based on config.yaml.
    Swap provider with one config line — no code changes anywhere.
    """
    provider: str = get("llm.provider", "ollama")

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            base_url=get("llm.ollama.base_url", "http://localhost:11434"),
            model=get("llm.ollama.model", "gemma2:2b"),
            temperature=get("llm.ollama.temperature", 0.1),
        )

    if provider == "groq":
        import os
        from langchain_groq import ChatGroq
        return ChatGroq(
            model=get("llm.groq.model", "llama-3.3-70b-versatile"),
            temperature=get("llm.groq.temperature", 0.1),
            max_tokens=get("llm.groq.max_tokens", 2048),
            api_key=os.environ.get("GROQ_API_KEY"),
        )

    raise ValueError(f"Unknown LLM provider in config: '{provider}'")


# ── LangGraph shared state schema ─────────────────────────────────────────────

class GraphState(TypedDict):
    """
    Shared state that flows through every node in the LangGraph StateGraph.
    Annotated[list, operator.add] means node outputs are APPENDED, not replaced —
    so multiple agents can each add their findings without overwriting each other.
    """
    # Input
    query: str
    customer_id: str | None

    # Append-only lists — each node adds to these
    findings: Annotated[list[str], operator.add]
    conflicts: Annotated[list[dict], operator.add]
    decisions: Annotated[list[dict], operator.add]
    completed_agents: Annotated[list[str], operator.add]

    # Per-agent structured outputs (overwritten by each agent)
    account_data: dict
    feature_data: dict
    contract_data: dict
    escalation_data: dict

    # Orchestrator-owned fields
    plan: dict
    conflict_resolution: str
    final_response: str
    outcome: str
    escalation_ticket: str | None
    elapsed_ms: float


# ── Base node ─────────────────────────────────────────────────────────────────

class BaseNode:
    """
    Shared helpers for all LangGraph agent nodes.
    Nodes are plain callables (__call__) that accept GraphState and return a partial update dict.
    """

    def __init__(self, name: str):
        self.name = name
        self._verbose: bool = get("logging.verbose_agent_reasoning", False)
        self._llm = get_llm()

    def call_llm(self, prompt: str) -> str:
        from langchain_core.messages import HumanMessage
        try:
            response = self._llm.invoke([HumanMessage(content=prompt)])
            return response.content.strip()
        except Exception as exc:
            logger.error(f"[{self.name}] LLM call failed: {exc}")
            raise

    def parse_json(self, text: str) -> dict:
        """Strip markdown fences and parse JSON. Finds first { if prose precedes it."""
        cleaned = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
        brace = cleaned.find("{")
        if brace > 0:
            cleaned = cleaned[brace:]
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning(f"[{self.name}] JSON parse failed: {text[:120]}")
            return {"raw": text}

    async def call_tool(self, tool, **kwargs):
        """Call a BaseTool instance and return its ToolResult."""
        return await tool.call(**kwargs)
