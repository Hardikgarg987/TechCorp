# TechCorp Agentic AI Support System

[Open the support desk](https://techcorp-ai-support-djpn.onrender.com/) · Try the fictional SLA ticket and adjust the number of hours. The sample needs no account or API key. The first visit can take a moment.


### Try a sample ticket

Run `python -m pip install streamlit pyyaml python-dotenv` and `python -m streamlit run ui.py`. Choose **SLA violation** and vary the wait time to see when the example crosses its contractual target. Sample mode uses the bundled records and local rules. It never calls an LLM or sends tickets. Install the full dependencies below before switching to live agents.


A LangGraph support assistant that routes questions to specialized agents using mock customer, feature and contract records. The default model provider is Groq. Ollama and Langfuse tracing are optional.

Try the account and contract scenarios with fictional data. External model providers receive the prompts sent to them.

---

## Architecture

```
Customer Query
      │
      ▼
┌─────────────────────┐
│  OrchestratorAgent  │  ← LLM-driven planning & routing
└──────────┬──────────┘
           │  creates execution plan (sequential + parallel)
    ┌──────┼────────────────────┐
    ▼      ▼         ▼         ▼
AccountAgent  FeatureAgent  ContractAgent  EscalationAgent
    │              │              │              │
    └──────────────┴──────────────┘              │
           SharedContext (memory)                │
           StateManager  (tracing)               │
           Langfuse      (observability)         │
                                                 ▼
                                         Ticket + Human team
```

### Key design decisions

| Decision | Choice | Reason |
|---|---|---|
| Routing | LLM-driven JSON plan | Avoids hardcoded if/else chains |
| LLM switch | `config.yaml → provider` | Zero code changes to swap Ollama → Groq |
| Memory | SharedContext (in-memory) | Fast, per-investigation, cross-agent |
| Conflict detection | FeatureAgent reads doc `known_issues` | Data-driven, not pattern-matched |
| Escalation rules | Config-driven priority_rules map | Add new rules without code changes |
| Tool failures | Random injection via `failure_rate` | Realistic resilience testing |

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Choose a provider

Copy `.env.example` to `.env` and set `GROQ_API_KEY` for the default Groq provider. To use a local model instead, run `ollama pull gemma2:2b`, start Ollama and set `TECHCORP_LLM__PROVIDER=ollama` in the environment.

### 3. Start the interface

Run `python -m streamlit run ui.py`. Select a sample customer and try a quick scenario. Tracing defaults to off. To enable it for synthetic examples, set `TECHCORP_LANGFUSE__ENABLED=true` and configure the Langfuse keys.

---

## Running

```bash
# Run a custom query
python main.py --query "How do I enable dark mode?" --customer CUST-005

# Run a specific numbered scenario
python main.py --scenario 3

# Run all 5 scenarios and save results
python main.py --all

# Verbose output (shows agent reasoning and findings)
python main.py --all --verbose

# List all test scenarios
python main.py --list
```

---

## Deploy on Render (Streamlit UI)

This repo is now Render-ready with `render.yaml`.

### Option A: Blueprint deploy (recommended)

1. Push this repo to GitHub
2. In Render, choose **New +** -> **Blueprint**
3. Select this repository
4. Render will read `render.yaml` and create the web service
5. In Render dashboard, add secret values:
  - `GROQ_API_KEY`
  - `LANGFUSE_PUBLIC_KEY` (optional)
  - `LANGFUSE_SECRET_KEY` (optional)

### Option B: Manual Web Service deploy

- **Environment**: `Python`
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**:

```bash
streamlit run ui.py --server.address 0.0.0.0 --server.port $PORT --server.headless true
```

Set these environment variables in Render:

- `PYTHON_VERSION=3.11.11`
- `TECHCORP_LLM__PROVIDER=groq`
- `GROQ_API_KEY=<your key>`
- `TECHCORP_LANGFUSE__ENABLED=false` by default
- `LANGFUSE_PUBLIC_KEY=<optional>`
- `LANGFUSE_SECRET_KEY=<optional>`
- `LANGFUSE_BASE_URL=https://cloud.langfuse.com`

### Important notes for Render

- Do not use `ollama` provider on Render unless you run your own reachable Ollama host; Render cannot use your local `http://localhost:11434`.
- `results/` files are written to ephemeral disk on Render; they reset on redeploy/restart.
- `.env` is not used in production on Render; configure all secrets in Render Environment Variables.

---

## Test Scenarios

| # | Name | Customer | Complexity |
|---|---|---|---|
| 1 | Basic feature question | CUST-005 | Low |
| 2 | Plan-to-feature mismatch | CUST-001 | Medium |
| 3 | Contradictory information | CUST-002 | High |
| 4 | SLA violation | CUST-003 | High |
| 5 | Account configuration help | CUST-004 | Medium |

---

## Project Structure

```
techcorp_ai/
├── main.py                        ← CLI entry point
├── config.yaml                    ← ALL settings (no hardcoding elsewhere)
├── config_loader.py               ← Dot-notation config accessor + env overrides
├── requirements.txt
│
├── agents/
│   ├── base_agent.py              ← LLM factory, retry, tool calling
│   ├── orchestrator.py            ← LLM-driven planning, routing, synthesis
│   ├── account_agent.py           ← Billing, plan, status investigation
│   ├── feature_agent.py           ← Feature matrix, docs, conflict detection
│   ├── contract_agent.py          ← SLA validation, entitlements
│   └── escalation_agent.py        ← Ticket creation, routing
│
├── tools/
│   ├── tool_base.py               ← Latency sim, failure injection, timeout
│   ├── account_tools.py           ← lookup_customer, billing, status, features
│   ├── feature_tools.py           ← matrix, docs, validate, limits
│   ├── contract_tools.py          ← lookup, terms, SLA check, entitlements
│   ├── escalation_tools.py        ← create ticket, route, notify, log
│   └── mock_data/
│       ├── customers.json         ← 5 test customers
│       ├── features.json          ← Feature matrix + docs + known issues
│       └── contracts.json         ← 5 contracts with SLA terms
│
├── memory/
│   ├── shared_context.py          ← Cross-agent findings, conflicts, decisions
│   └── state_manager.py           ← Investigation lifecycle, JSON serialisation
│
├── monitoring/
│   ├── langfuse_config.py         ← Client init + no-op stub fallback
│   └── tracing_utils.py           ← Span, generation, event helpers
│
└── results/                       ← Auto-created; JSON outputs saved here
```

---

## Configuration Reference

All settings in `config.yaml`. Override any value with env var:
`TECHCORP_LLM__PROVIDER=groq` sets `cfg["llm"]["provider"] = "groq"`.

| Key | Default | Description |
|---|---|---|
| `llm.provider` | `groq` | Active LLM: `ollama` or `groq` |
| `llm.ollama.model` | `gemma2:2b` | Any model pulled in Ollama |
| `tools.failure_rate` | `0.05` | Fraction of tool calls that randomly fail |
| `tools.latency_range_ms` | `[50, 300]` | Simulated tool response time |
| `memory.conversation_window` | `10` | Max conversation turns kept in memory |
| `escalation.priority_rules` | see config | Maps issue types to priority levels |
| `logging.verbose_agent_reasoning` | `false` | Log full agent prompts/responses |

---

## Known Limitations

- Customer ID must appear in the query text (e.g. `CUST-002`) or be passed via `--customer`
- Gemma 4B may hallucinate JSON plan structure on complex queries — the orchestrator retries up to `max_plan_retries` times and falls back to a safe sequential plan
- Langfuse trace export requires a live Langfuse account; the system runs fully without it
- In-memory SharedContext does not persist across separate `python main.py` invocations

---

## Extending the System

### Add a new agent
1. Create `agents/my_agent.py` extending `BaseAgent`
2. Add tools to `tools/my_tools.py`
3. Register in `orchestrator.py → AGENT_REGISTRY`
4. Add description to `AGENT_DESCRIPTIONS`
5. No changes to `config.yaml` required (agent config block is optional)

### Add a new escalation rule
Edit `config.yaml`:
```yaml
escalation:
  priority_rules:
    my_new_issue_type: "urgent"
  routing:
    urgent: "tier3-support"
```

### Switch LLM provider
```yaml
llm:
  provider: groq
```

That's it.

## Routing and local diagnostics

This project supersedes the archived [feedback experiment](https://github.com/Hardikgarg987/Techcorp_with_feedback).
The live graph follows the supervisor plan, skips completed specialists and
escalates conflicting evidence once before resolution. The archived version
retains the alternative supervisor loop and UI for comparison.

Set TECHCORP_TRACE=1 before starting the live graph to print node names,
elapsed time and finding counts to stderr. These traces omit query text,
customer IDs and finding contents. Tracing is off by default and the
offline sample does not invoke the live graph.

Run the offline checks with `python -m pytest -q test_sample.py test_routing.py`.
