"""LangGraph agent graph definition."""
from langgraph.graph import StateGraph, END
from .state import AgentState
from .nodes import (
    conversation_node,
    tool_decision_node,
    confirmation_pending_node,
    response_generation_node,
)


def _route_after_tool_decision(state: AgentState) -> str:
    """Route based on whether a tool confirmation is needed."""
    if state.get("pending_confirmation"):
        return "confirmation_pending"
    return "response_generation"


def build_agent_graph() -> StateGraph:
    """Build and compile the LangGraph agent."""
    builder = StateGraph(AgentState)

    # Add nodes
    builder.add_node("conversation", conversation_node)
    builder.add_node("tool_decision", tool_decision_node)
    builder.add_node("confirmation_pending", confirmation_pending_node)
    builder.add_node("response_generation", response_generation_node)

    # Set entry point
    builder.set_entry_point("conversation")

    # Edges
    builder.add_edge("conversation", "tool_decision")
    builder.add_conditional_edges(
        "tool_decision",
        _route_after_tool_decision,
        {
            "confirmation_pending": "confirmation_pending",
            "response_generation": "response_generation",
        },
    )
    builder.add_edge("confirmation_pending", END)
    builder.add_edge("response_generation", END)

    return builder.compile()


# Global compiled graph
agent_graph = build_agent_graph()
