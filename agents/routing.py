"""Local, opt-in traces and bounded routing for the live agent graph."""
import os
import sys
import time


def traced_node(name, node):
    """Only graph-owned names, timing and counts may reach the terminal."""
    def invoke(state):
        if os.getenv("TECHCORP_TRACE") != "1":
            return node(state)
        started = time.perf_counter()
        try:
            result = node(state)
        except Exception:
            print(f"[trace] {name} failed", file=sys.stderr)
            raise
        elapsed = (time.perf_counter() - started) * 1000
        print(f"[trace] {name} {elapsed:.1f}ms findings={len(result.get('findings') or [])}",
              file=sys.stderr)
        return result
    return invoke


def next_step(state, specialists, current=None):
    """Visit each specialist at most once, then handle escalation and conflicts."""
    plan = state.get("plan") or {}
    completed = set(state.get("completed_agents") or [])
    if current:
        completed.add(current)
    escalate = bool(plan.get("needs_escalation"))
    for phase in ("parallel", "sequential"):
        steps = plan.get(phase)
        if not isinstance(steps, list):
            continue
        for name in steps:
            if name == "EscalationAgent":
                escalate = True
            elif isinstance(name, str) and name in specialists and name not in completed:
                return name

    conflicts = bool(state.get("conflicts"))
    sla = any("SLA VIOLATED" in f for f in state.get("findings", []))
    query = state.get("query", "").lower()
    impact = any(term in query for term in ("revenue", "cost us", "production down"))
    if "EscalationAgent" not in completed and (escalate or conflicts or sla or impact):
        return "EscalationAgent"
    return "conflict_resolver" if conflicts else "synthesiser"
