import pytest

from agents.routing import next_step, traced_node

AGENTS = {"AccountAgent", "FeatureAgent", "ContractAgent", "EscalationAgent"}


def test_plan_is_bounded_and_skips_invalid_or_completed_agents():
    state = {"plan": {"parallel": ["unknown", {}, "AccountAgent", "AccountAgent"],
                      "sequential": ["FeatureAgent", "EscalationAgent"]},
             "completed_agents": []}
    for expected in ["AccountAgent", "FeatureAgent", "EscalationAgent"]:
        assert next_step(state, AGENTS) == expected
        state["completed_agents"].append(expected)
    assert next_step(state, AGENTS) == "synthesiser"
    assert next_step({"plan": {"parallel": ["AccountAgent"]}}, AGENTS,
                     "AccountAgent") == "synthesiser"


def test_conflict_escalates_once_before_resolution():
    state = {"conflicts": ["mismatch"]}
    assert next_step(state, AGENTS) == "EscalationAgent"
    assert next_step(state, AGENTS, "EscalationAgent") == "conflict_resolver"


@pytest.mark.parametrize("state", [{"query": "production down"},
                                  {"findings": ["SLA VIOLATED"]},
                                  {"plan": {"needs_escalation": True}}])
def test_urgent_cases_even_without_specialists(state):
    assert next_step(state, AGENTS) == "EscalationAgent"


def test_trace_is_opt_in_and_omits_customer_data(monkeypatch, capsys):
    node = traced_node("FeatureAgent", lambda s: {"findings": [s["query"]]})
    state = {"query": "private"}
    monkeypatch.delenv("TECHCORP_TRACE", raising=False)
    assert node(state) == {"findings": ["private"]}
    assert not capsys.readouterr().err
    monkeypatch.setenv("TECHCORP_TRACE", "1")
    assert node(state) == {"findings": ["private"]}
    output = capsys.readouterr().err
    assert "FeatureAgent" in output and "findings=1" in output and "private" not in output


def test_compiled_graph_with_scripted_nodes(monkeypatch, capsys):
    from agents import orchestrator as graph

    monkeypatch.setenv("TECHCORP_TRACE", "1")
    monkeypatch.setattr(graph, "SupervisorNode", lambda: lambda state: {
        "plan": {"parallel": ["AccountAgent", "AccountAgent"]}})
    monkeypatch.setattr(graph, "AGENT_NODES", {
        "AccountAgent": lambda: lambda state: {
            "completed_agents": ["AccountAgent"], "conflicts": [{"issue": "private"}]},
        "EscalationAgent": lambda: lambda state: {"completed_agents": ["EscalationAgent"]},
    })
    monkeypatch.setattr(graph, "ConflictResolverNode", lambda: lambda state: {
        "conflict_resolution": "resolved"})
    monkeypatch.setattr(graph, "SynthesiserNode", lambda: lambda state: {
        "final_response": state["conflict_resolution"]})
    result = graph.run_graph("private", "customer-123")
    assert result["completed_agents"] == ["AccountAgent", "EscalationAgent"]
    assert result["final_response"] == "resolved"
    log = capsys.readouterr().err
    assert log.count("[trace] AccountAgent ") == 1
    assert "private" not in log and "customer-123" not in log
