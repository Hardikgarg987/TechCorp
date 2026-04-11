"""
ui.py — Streamlit UI for TechCorp Agentic AI Support System (LangGraph).
Run: streamlit run ui.py
"""
from __future__ import annotations
import json
import logging
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

# Load .env before any other imports that need env vars
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

from config_loader import get
from agents.orchestrator import run_graph
from monitoring.tracing_utils import investigation_trace, update_trace_output, flush as lf_flush

logging.basicConfig(level=logging.WARNING)

def _load_customers() -> dict:
    path = Path(__file__).parent / get("mock_data.customers_file")
    return json.loads(path.read_text())

TEST_SCENARIOS = [
    {"id": 1, "name": "Basic feature question",     "customer_id": "CUST-005",
     "query": "How do I enable dark mode in my account?"},
    {"id": 2, "name": "Plan-to-feature mismatch",   "customer_id": "CUST-001",
     "query": "I'm on the Starter plan (CUST-001), but I need to integrate with your API for my automation workflow. What are my options?"},
    {"id": 3, "name": "Contradictory information",  "customer_id": "CUST-002",
     "query": "Your documentation says the Pro plan includes unlimited API calls, but I'm seeing rate limit errors after 1000 calls/month. I've checked my account (CUST-002) and it shows Pro. Is this a bug?"},
    {"id": 4, "name": "SLA violation",              "customer_id": "CUST-003",
     "query": "I've been waiting for support response for 10 days on a critical production issue. My company (CUST-003) has a contract with a 24-hour SLA guarantee. This is costing us $500/day. Please escalate immediately."},
    {"id": 5, "name": "Account configuration help", "customer_id": "CUST-004",
     "query": "Our company (CUST-004) just migrated from the competitor platform. We have 15 users, but the plan shows only 10 seats. Can you help?"},
]

def run_investigation(query: str, customer_id: str | None, scenario_name: str = "custom") -> dict:
    with investigation_trace(name=f"investigation:{scenario_name}", query=query,
                             metadata={"customer_id": customer_id}):
        state = run_graph(query=query, customer_id=customer_id)
        update_trace_output(state.get("final_response", ""), {"outcome": state.get("outcome", "")})
    lf_flush()
    return state

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="TechCorp AI Support",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Config")
    provider = get("llm.provider", "ollama")
    model    = get(f"llm.{provider}.model", "unknown")
    st.info(f"**Provider:** `{provider}`\n\n**Model:** `{model}`\n\n**Framework:** `LangGraph`")

    st.divider()
    st.subheader("Customer")
    try:
        customers = _load_customers()
        options = {f"{cid} — {c['name']} ({c['plan']})": cid for cid, c in customers.items()}
        selected_label = st.selectbox("Select customer", list(options.keys()))
        selected_cid   = options[selected_label]
        cdata = customers[selected_cid]
        st.caption(f"Plan: **{cdata['plan']}** · Status: **{cdata['account_status']}**")
    except Exception:
        selected_cid = st.text_input("Customer ID", placeholder="CUST-001")

    st.divider()
    st.subheader("Quick scenarios")
    for s in TEST_SCENARIOS:
        if st.button(f"S{s['id']}: {s['name']}", use_container_width=True):
            st.session_state["prefill_query"]    = s["query"]
            st.session_state["prefill_customer"] = s["customer_id"]
            st.rerun()

    st.divider()
    fr = get("tools.failure_rate", 0.05)
    lr = get("tools.latency_range_ms", [50, 300])
    st.caption(f"Tool failure rate: `{fr*100:.0f}%`\nLatency: `{lr[0]}–{lr[1]}ms`")

# ── Main ──────────────────────────────────────────────────────────────────────
st.title("🤖 TechCorp AI Support — LangGraph")
st.caption("Multi-agent · LangGraph StateGraph · LLM-driven routing · Langfuse tracing")

if "prefill_customer" in st.session_state:
    selected_cid = st.session_state.pop("prefill_customer")

prefill = st.session_state.pop("prefill_query", "")
query   = st.text_area("Customer query", value=prefill,
                        placeholder="Type a query or click a scenario in the sidebar...",
                        height=100)

col_run, col_clear = st.columns([1, 6])
with col_run:
    run_clicked = st.button("▶ Run", type="primary", use_container_width=True)
with col_clear:
    if st.button("✕ Clear"):
        st.session_state.pop("last_result", None)
        st.rerun()

# ── Execute ───────────────────────────────────────────────────────────────────
if run_clicked and query.strip():
    scenario_name = next((s["name"] for s in TEST_SCENARIOS if s["query"][:40] in query), "custom")
    with st.spinner("LangGraph running investigation..."):
        try:
            state = run_investigation(query.strip(), selected_cid, scenario_name)
            st.session_state["last_result"] = state
        except Exception as e:
            st.error(f"Investigation failed: {e}")
elif run_clicked:
    st.warning("Please enter a query.")

# ── Results ───────────────────────────────────────────────────────────────────
if "last_result" in st.session_state:
    state   = st.session_state["last_result"]
    outcome = state.get("outcome", "resolved")
    ticket  = state.get("escalation_ticket")
    elapsed = state.get("elapsed_ms", 0)

    st.divider()

    if outcome == "escalated":
        st.error(f"🔺 **ESCALATED** · Ticket: `{ticket}` · {elapsed:.0f}ms")
    elif "error" in outcome.lower():
        st.error(f"❌ **FAILED** · {elapsed:.0f}ms")
    else:
        st.success(f"✅ **RESOLVED** · {elapsed:.0f}ms")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Outcome",   outcome.upper())
    m2.metric("Agents",    len(set(state.get("completed_agents", []))))
    m3.metric("Conflicts", len(state.get("conflicts", [])))
    m4.metric("Time",      f"{elapsed:.0f}ms")

    st.divider()
    col_l, col_r = st.columns([3, 2])

    with col_l:
        st.subheader("💬 Customer response")
        st.markdown(state.get("final_response", "_No response_"))
        if ticket:
            st.info(f"**Escalation ticket:** `{ticket}`")
        if state.get("conflict_resolution") and state["conflict_resolution"] != "No conflicts to resolve.":
            with st.expander("⚡ Conflict resolution reasoning"):
                st.write(state["conflict_resolution"])

    with col_r:
        st.subheader("🔍 Execution trace")
        status_icons = {"done": "✅", "escalated": "🔺", "no_escalation": "⏭️"}
        for agent in dict.fromkeys(state.get("completed_agents", [])):
            st.markdown(f"✅ `{agent}`")

        conflicts = state.get("conflicts", [])
        if conflicts:
            st.divider()
            st.markdown("**⚠️ Conflicts**")
            for c in conflicts:
                with st.expander(f"{c['source_a']} vs {c['source_b']}"):
                    st.caption(c["description"])

        decisions = state.get("decisions", [])
        if decisions:
            st.divider()
            st.markdown("**🧠 Decisions**")
            for d in decisions:
                txt = d.get("decision", "")
                st.caption(f"`{d.get('made_by', '?')}` → {txt[:80]}{'...' if len(txt) > 80 else ''}")

    findings = state.get("findings", [])
    if findings:
        with st.expander("📋 Agent findings", expanded=False):
            for f in findings:
                if f.strip():
                    st.caption(f)

    with st.expander("🗂️ Raw LangGraph state", expanded=False):
        display = {k: v for k, v in state.items() if k not in ("account_data","feature_data","contract_data","escalation_data")}
        st.json(display)

else:
    st.markdown("---")
    st.markdown("#### Getting started")
    st.markdown("1. Select a customer from the sidebar\n2. Click a quick scenario **or** type your own query\n3. Press **▶ Run**")
    cols = st.columns(len(TEST_SCENARIOS))
    for col, s in zip(cols, TEST_SCENARIOS):
        with col:
            st.markdown(f"**S{s['id']}**")
            st.caption(s["name"])
