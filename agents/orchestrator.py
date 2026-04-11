"""
orchestrator.py — LangGraph StateGraph orchestrator.

Builds a StateGraph with:
  - supervisor node: LLM-driven plan → conditional routing
  - 4 specialist agent nodes: AccountAgent, FeatureAgent, ContractAgent, EscalationAgent
  - conflict_resolver node: LLM-driven conflict synthesis
  - synthesiser node: final customer response

Graph edges use conditional routing — the supervisor decides which agents to call
based on LLM analysis of the query. Not if/else — the LLM returns a JSON plan.
"""
from __future__ import annotations
import json
import logging
import time

from langgraph.graph import StateGraph, END

from agents.base_agent import BaseNode, GraphState, get_llm
from agents.account_agent import AccountNode
from agents.contract_agent import ContractNode
from agents.escalation_agent import EscalationNode
from agents.feature_agent import FeatureNode
from config_loader import get

logger = logging.getLogger(__name__)

# Agent registry — add new agents here without touching graph logic
AGENT_NODES: dict[str, type] = {
    "AccountAgent":    AccountNode,
    "FeatureAgent":    FeatureNode,
    "ContractAgent":   ContractNode,
    "EscalationAgent": EscalationNode,
}

AGENT_DESCRIPTIONS = {
    "AccountAgent":    "Investigates customer account: plan tier, billing, status, enabled features.",
    "FeatureAgent":    "Checks feature availability, docs, validates config, detects doc/system contradictions.",
    "ContractAgent":   "Reviews contracts, validates SLA compliance, checks entitlements and custom terms.",
    "EscalationAgent": "Determines if human intervention is required, creates escalation tickets.",
}


# ── Supervisor node ───────────────────────────────────────────────────────────

class SupervisorNode(BaseNode):
    """
    Entry node. Uses LLM to produce an execution plan as JSON,
    then stores it in state so the router can direct flow.
    """

    def __init__(self):
        super().__init__("Orchestrator")
        self._max_retries: int = get("agents.orchestrator.max_plan_retries", 2)

    def __call__(self, state: GraphState) -> dict:
        query = state["query"]
        agent_desc = "\n".join(f"- {k}: {v}" for k, v in AGENT_DESCRIPTIONS.items())

        prompt = f"""You are the Orchestrator for TechCorp AI support.

CUSTOMER QUERY: {query}

Available agents:
{agent_desc}

Produce a JSON execution plan with these keys:
- "sequential": ordered list of agent names to run one after another
- "parallel": list of agents that can run simultaneously (no dependencies between them)
- "needs_escalation": true/false
- "reasoning": one sentence explanation

Rules:
- AccountAgent must run before ContractAgent (ContractAgent needs account data)
- EscalationAgent always runs LAST and only in sequential
- For simple single-domain questions, use only 1 agent
- IMPORTANT: output raw JSON only. Do not wrap in markdown. Do not add backticks. Start with {{ and end with }}

Example: {{"sequential": ["AccountAgent", "FeatureAgent"], "parallel": [], "needs_escalation": false, "reasoning": "Simple feature query."}}
"""
        plan = {"sequential": ["AccountAgent", "FeatureAgent"], "parallel": [], "needs_escalation": False, "reasoning": "fallback"}

        for attempt in range(self._max_retries + 1):
            try:
                raw = self.call_llm(prompt)
                parsed = self.parse_json(raw)
                if "raw" not in parsed:  # parse succeeded
                    parsed.setdefault("sequential", [])
                    parsed.setdefault("parallel", [])
                    parsed.setdefault("needs_escalation", False)
                    parsed.setdefault("reasoning", "")
                    plan = parsed
                    break
            except Exception as e:
                logger.warning(f"[Orchestrator] Plan attempt {attempt} failed: {e}")

        logger.info(f"[Orchestrator] Plan: {plan}")
        return {
            "plan": plan,
            "decisions": [{"decision": f"Plan: {plan['reasoning']}", "made_by": "Orchestrator", "reasoning": str(plan)}],
        }


# ── Conflict resolver node ────────────────────────────────────────────────────

class ConflictResolverNode(BaseNode):

    def __init__(self):
        super().__init__("ConflictResolver")

    def __call__(self, state: GraphState) -> dict:
        conflicts = state.get("conflicts", [])
        if not conflicts:
            return {"conflict_resolution": "No conflicts to resolve."}

        prompt = f"""You are the Orchestrator for TechCorp support.
Conflicting information was found:

CONFLICTS:
{json.dumps(conflicts, indent=2)}

AGENT FINDINGS:
{chr(10).join(state.get('findings', []))}

CUSTOMER QUERY: {state['query']}

Determine:
1. Most likely ground truth
2. Documentation error, bug, or misconfiguration?
3. What to tell the customer

Respond in 2-3 clear, factual sentences.
"""
        try:
            resolution = self.call_llm(prompt)
        except Exception as e:
            resolution = f"Conflict resolution failed: {e}"

        return {
            "conflict_resolution": resolution,
            "decisions": [{"decision": f"Conflict resolved: {resolution[:80]}", "made_by": "Orchestrator", "reasoning": resolution}],
        }


# ── Synthesiser node ──────────────────────────────────────────────────────────

class SynthesiserNode(BaseNode):

    def __init__(self):
        super().__init__("Synthesiser")

    def __call__(self, state: GraphState) -> dict:
        findings_text = "\n".join(state.get("findings", []))
        conflict_resolution = state.get("conflict_resolution", "")
        ticket_id = state.get("escalation_ticket")
        escalation_note = f"\nEscalation ticket created: {ticket_id}" if ticket_id else ""

        prompt = f"""You are TechCorp's AI support system writing a final response to a customer.

CUSTOMER QUERY:
{state['query']}

INVESTIGATION FINDINGS:
{findings_text}

CONFLICT RESOLUTION:
{conflict_resolution}
{escalation_note}

Write a clear, professional, empathetic final response.
- Be specific: use plan names, feature names, limits, ticket IDs from the findings
- If a conflict was found (doc error), acknowledge and apologise
- If escalated, mention ticket ID and next steps
- If resolved, provide clear actionable instructions
- Tone: professional, helpful, human
- Length: 3-5 sentences unless instructions are needed
"""
        try:
            response = self.call_llm(prompt)
        except Exception as e:
            response = f"[ERROR] Final synthesis failed: {e}"

        outcome = "escalated" if ticket_id else "resolved"
        return {
            "final_response": response,
            "outcome": outcome,
            "decisions": [{"decision": f"Outcome: {outcome}", "made_by": "Orchestrator", "reasoning": "Synthesis complete"}],
        }


# ── Graph builder ─────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """
    Constructs the LangGraph StateGraph.

    Flow:
      supervisor → [parallel agents] → sequential agents → conflict_resolver → synthesiser → END

    Routing is conditional — the supervisor's plan dict drives which nodes run.
    """
    graph = StateGraph(GraphState)

    # Add all nodes
    graph.add_node("supervisor",         SupervisorNode())
    graph.add_node("AccountAgent",       AccountNode())
    graph.add_node("FeatureAgent",       FeatureNode())
    graph.add_node("ContractAgent",      ContractNode())
    graph.add_node("EscalationAgent",    EscalationNode())
    graph.add_node("conflict_resolver",  ConflictResolverNode())
    graph.add_node("synthesiser",        SynthesiserNode())

    # Entry point
    graph.set_entry_point("supervisor")

    # Conditional routing from supervisor based on plan
    def route_from_supervisor(state: GraphState) -> str:
        plan = state.get("plan", {})
        parallel = plan.get("parallel", [])
        sequential = plan.get("sequential", [])

        # First: run parallel agents (if any valid ones)
        valid_parallel = [a for a in parallel if a in AGENT_NODES and a != "EscalationAgent"]
        if valid_parallel:
            return valid_parallel[0]  # LangGraph fans out from here via parallel edges

        # Then: run first sequential agent
        valid_seq = [a for a in sequential if a in AGENT_NODES]
        if valid_seq:
            return valid_seq[0]

        # No agents needed — go straight to synthesis
        return "synthesiser"

    # We use a hub-and-spoke pattern:
    # supervisor decides first agent; after each agent, a router decides what runs next
    graph.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "AccountAgent":    "AccountAgent",
            "FeatureAgent":    "FeatureAgent",
            "ContractAgent":   "ContractAgent",
            "EscalationAgent": "EscalationAgent",
            "synthesiser":     "synthesiser",
        }
    )

    # After each specialist agent, route to the next pending agent or conflict resolver
    for agent_name in ["AccountAgent", "FeatureAgent", "ContractAgent", "EscalationAgent"]:
        graph.add_conditional_edges(
            agent_name,
            _make_next_agent_router(agent_name),
            {
                "AccountAgent":    "AccountAgent",
                "FeatureAgent":    "FeatureAgent",
                "ContractAgent":   "ContractAgent",
                "EscalationAgent": "EscalationAgent",
                "conflict_resolver": "conflict_resolver",
                "synthesiser":     "synthesiser",
            }
        )

    graph.add_edge("conflict_resolver", "synthesiser")
    graph.add_edge("synthesiser", END)

    return graph.compile()


def _make_next_agent_router(current_agent: str):
    """
    Returns a routing function for the given agent.
    After current_agent completes, decides which node to visit next
    based on the plan and what has already completed.
    """
    def router(state: GraphState) -> str:
        plan = state.get("plan", {})
        completed = set(state.get("completed_agents", []))
        conflicts = state.get("conflicts", [])

        all_planned = plan.get("parallel", []) + plan.get("sequential", [])
        valid_planned = [a for a in all_planned if a in AGENT_NODES]

        # Find next agent that hasn't run yet (respecting order)
        for agent in valid_planned:
            if agent not in completed and agent != "EscalationAgent":
                return agent

        # Check if escalation is needed
        needs_escalation = plan.get("needs_escalation", False)
        if not needs_escalation:
            # Check findings for escalation triggers
            findings = state.get("findings", [])
            query = state.get("query", "").lower()
            sla_violated = any("SLA VIOLATED" in f for f in findings)
            revenue_hit = any(kw in query for kw in ["revenue", "cost us", "production down"])
            needs_escalation = sla_violated or revenue_hit or bool(conflicts)

        if needs_escalation and "EscalationAgent" not in completed:
            return "EscalationAgent"

        # Go to conflict resolver if there are conflicts, else straight to synthesis
        if conflicts:
            return "conflict_resolver"
        return "synthesiser"

    return router


# ── Public runner ─────────────────────────────────────────────────────────────

def run_graph(query: str, customer_id: str | None) -> GraphState:
    """
    Compile and run the LangGraph for one investigation.
    Returns the final GraphState.
    """
    app = build_graph()

    initial_state: GraphState = {
        "query": query,
        "customer_id": customer_id,
        "findings": [],
        "conflicts": [],
        "decisions": [],
        "completed_agents": [],
        "account_data": {},
        "feature_data": {},
        "contract_data": {},
        "escalation_data": {},
        "plan": {},
        "conflict_resolution": "",
        "final_response": "",
        "outcome": "",
        "escalation_ticket": None,
        "elapsed_ms": 0.0,
    }

    start = time.monotonic()
    result = app.invoke(initial_state)
    result["elapsed_ms"] = round((time.monotonic() - start) * 1000, 1)
    return result
