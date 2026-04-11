"""
main.py — Entry point for TechCorp Agentic AI Support System.
Uses LangGraph StateGraph for orchestration (per spec requirement).

Usage:
  python main.py --query "How do I enable dark mode?" --customer CUST-005
  python main.py --scenario 1
  python main.py --all
  python main.py --all --verbose
"""
from __future__ import annotations
import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# Load .env before any other imports that need env vars
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

from config_loader import get
from agents.orchestrator import run_graph
from monitoring.tracing_utils import investigation_trace, update_trace_output, flush as lf_flush

LOG_LEVEL = get("logging.level", "INFO")
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")

TEST_SCENARIOS: list[dict] = [
    {
        "id": 1, "name": "Basic feature question", "customer_id": "CUST-005",
        "query": "How do I enable dark mode in my account?",
    },
    {
        "id": 2, "name": "Plan-to-feature mismatch", "customer_id": "CUST-001",
        "query": (
            "I'm on the Starter plan (CUST-001), but I need to integrate with your API "
            "for my automation workflow. What are my options?"
        ),
    },
    {
        "id": 3, "name": "Contradictory information", "customer_id": "CUST-002",
        "query": (
            "Your documentation says the Pro plan includes unlimited API calls, "
            "but I'm seeing rate limit errors after 1000 calls/month. "
            "I've checked my account (CUST-002) and it shows Pro. "
            "Is this a bug, or am I misunderstanding something?"
        ),
    },
    {
        "id": 4, "name": "SLA violation", "customer_id": "CUST-003",
        "query": (
            "I've been waiting for support response for 10 days on a critical production issue. "
            "My company (CUST-003) has a contract with a 24-hour SLA guarantee. "
            "This is now costing us $500/day in lost revenue. "
            "Please verify if the SLA was violated and escalate this immediately."
        ),
    },
    {
        "id": 5, "name": "Account configuration help", "customer_id": "CUST-004",
        "query": (
            "Our company (CUST-004) just migrated from the competitor platform. "
            "We have 15 users, but the plan shows only 10 seats. "
            "Can you help me understand the licensing model and figure out how to set up all our users?"
        ),
    },
]


def run_investigation(
    query: str,
    customer_id: str | None,
    scenario_name: str = "custom",
    verbose: bool = False,
) -> dict:
    print(f"\n{'─' * 60}")
    print(f"  Query   : {query[:80]}{'...' if len(query) > 80 else ''}")
    print(f"  Customer: {customer_id or 'not specified'}")
    print(f"{'─' * 60}")

    with investigation_trace(
        name=f"investigation:{scenario_name}",
        query=query,
        metadata={"customer_id": customer_id, "scenario": scenario_name},
    ):
        state = run_graph(query=query, customer_id=customer_id)
        update_trace_output(state.get("final_response", ""), {"outcome": state.get("outcome", "")})

    outcome    = state.get("outcome", "resolved")
    response   = state.get("final_response", "[No response generated]")
    elapsed_ms = state.get("elapsed_ms", 0)
    ticket     = state.get("escalation_ticket")
    conflicts  = state.get("conflicts", [])

    print(f"\n  OUTCOME : {outcome.upper()}")
    print(f"  TIME    : {elapsed_ms:.0f}ms")
    if ticket:
        print(f"  TICKET  : {ticket}")
    if conflicts:
        print(f"  CONFLICTS: {len(conflicts)} detected")
    print(f"\n  RESPONSE:\n  {response}\n")

    if verbose:
        print("  AGENT PROGRESS:")
        for a in state.get("completed_agents", []):
            print(f"    {a}: done")
        print("\n  FINDINGS SUMMARY:")
        for f in state.get("findings", [])[:10]:
            print(f"    {f}")

    result = {
        "scenario": scenario_name,
        "customer_id": customer_id,
        "query": query,
        "outcome": outcome,
        "response": response,
        "elapsed_ms": elapsed_ms,
        "agents_invoked": state.get("completed_agents", []),
        "conflicts_detected": len(conflicts),
        "escalation_ticket": ticket,
    }

    if get("output.save_json", True):
        results_dir = Path(get("output.results_dir", "results"))
        results_dir.mkdir(parents=True, exist_ok=True)
        fname = results_dir / f"investigation_{scenario_name.replace(' ', '_')}.json"
        fname.write_text(json.dumps(result, indent=2))
        logger.info(f"Saved to {fname}")

    lf_flush()
    return result


def run_all_scenarios(verbose: bool = False) -> None:
    all_results = []
    for scenario in TEST_SCENARIOS:
        result = run_investigation(
            query=scenario["query"],
            customer_id=scenario["customer_id"],
            scenario_name=scenario["name"],
            verbose=verbose,
        )
        all_results.append(result)

    results_dir = Path(get("output.results_dir", "results"))
    results_dir.mkdir(parents=True, exist_ok=True)
    out = results_dir / "query_results.json"
    out.write_text(json.dumps(all_results, indent=2))
    print(f"\n✓ All scenarios complete. Results saved to {out}")


def main():
    parser = argparse.ArgumentParser(
        description="TechCorp Agentic AI Support System (LangGraph)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --query "How do I enable dark mode?" --customer CUST-005
  python main.py --scenario 3
  python main.py --all --verbose
  python main.py --list
        """,
    )
    parser.add_argument("--query",    "-q", type=str)
    parser.add_argument("--customer", "-c", type=str)
    parser.add_argument("--scenario", "-s", type=int, choices=[1, 2, 3, 4, 5])
    parser.add_argument("--all",      "-a", action="store_true")
    parser.add_argument("--verbose",  "-v", action="store_true")
    parser.add_argument("--list",     "-l", action="store_true")
    args = parser.parse_args()

    if args.list:
        print("\nAvailable test scenarios:")
        for s in TEST_SCENARIOS:
            print(f"  {s['id']}. [{s['customer_id']}] {s['name']}")
            print(f"     {s['query'][:80]}...")
        return

    if args.all:
        run_all_scenarios(verbose=args.verbose)
        return

    if args.scenario:
        s = next(x for x in TEST_SCENARIOS if x["id"] == args.scenario)
        run_investigation(query=s["query"], customer_id=s["customer_id"],
                          scenario_name=s["name"], verbose=args.verbose)
        return

    if args.query:
        run_investigation(query=args.query, customer_id=args.customer,
                          scenario_name="custom", verbose=args.verbose)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
