"""LangGraph workflow assembly for the agent architecture."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.supervisor_agent import SupervisorAgent
from app.schemas.pipeline_state import PipelineState


def build_lead_workflow(supervisor: SupervisorAgent):
    """Create a stateful LangGraph workflow for the outreach pipeline."""
    graph = StateGraph(PipelineState)

    def discovery_node(state: PipelineState) -> PipelineState:
        output = supervisor.discovery_agent.run(state)
        recorded = supervisor.record_output(output)
        recorded.next_agent = "research"
        return recorded

    def research_node(state: PipelineState) -> PipelineState:
        output = supervisor.research_agent.run(state)
        return supervisor.record_output(output)

    def qualification_node(state: PipelineState) -> PipelineState:
        output = supervisor.qualification_agent.run(state)
        return supervisor.record_output(output)

    def contacts_node(state: PipelineState) -> PipelineState:
        output = supervisor.contact_agent.run(state)
        return supervisor.record_output(output)

    def strategy_node(state: PipelineState) -> PipelineState:
        output = supervisor.strategy_agent.run(state)
        return supervisor.record_output(output)

    def copy_node(state: PipelineState) -> PipelineState:
        output = supervisor.copy_agent.run(state)
        return supervisor.record_output(output)

    def qa_node(state: PipelineState) -> PipelineState:
        output = supervisor.qa_agent.run(state)
        return supervisor.record_output(output)

    def sending_node(state: PipelineState) -> PipelineState:
        output = supervisor.sending_agent.run(state)
        return supervisor.record_output(output)

    def reply_tracker_node(state: PipelineState) -> PipelineState:
        output = supervisor.reply_tracker_agent.run(state)
        return supervisor.record_output(output)

    def learning_node(state: PipelineState) -> PipelineState:
        output = supervisor.learning_agent.run(state)
        return supervisor.record_output(output)

    def supervisor_node(state: PipelineState) -> PipelineState:
        return supervisor.handle_validation(state, failed_agent=state.next_agent if state.next_agent == state.current_agent else None)

    def route(state: PipelineState) -> str:
        return state.next_agent

    graph.add_node("event_discovery", discovery_node)
    graph.add_node("research", research_node)
    graph.add_node("event_qualification", qualification_node)
    graph.add_node("contact_intelligence", contacts_node)
    graph.add_node("outreach_strategy", strategy_node)
    graph.add_node("outreach_copy", copy_node)
    graph.add_node("qa", qa_node)
    graph.add_node("sending", sending_node)
    graph.add_node("reply_tracker", reply_tracker_node)
    graph.add_node("learning", learning_node)
    graph.add_node("supervisor", supervisor_node)

    graph.add_edge(START, "event_discovery")
    graph.add_edge("event_discovery", "supervisor")
    graph.add_edge("research", "supervisor")
    graph.add_edge("event_qualification", "supervisor")
    graph.add_edge("contact_intelligence", "supervisor")
    graph.add_edge("outreach_strategy", "supervisor")
    graph.add_edge("outreach_copy", "supervisor")
    graph.add_edge("qa", "supervisor")
    graph.add_edge("sending", "supervisor")
    graph.add_edge("reply_tracker", "supervisor")
    graph.add_edge("learning", "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route,
        {
            "research": "research",
            "event_qualification": "event_qualification",
            "contact_intelligence": "contact_intelligence",
            "outreach_strategy": "outreach_strategy",
            "outreach_copy": "outreach_copy",
            "qa": "qa",
            "sending": "sending",
            "reply_tracker": "reply_tracker",
            "learning": "learning",
            "done": END,
        },
    )
    return graph.compile()
