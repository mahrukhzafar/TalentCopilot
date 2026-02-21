"""Agent state schema for LangGraph."""
from typing import Optional, Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """State passed through the LangGraph agent."""
    # Chat messages (LangGraph managed)
    messages: Annotated[list, add_messages]
    
    # Context
    session_summary: str               # Summarized older context
    workspace_context: str             # Candidate + repo info
    
    # Tenant/user scoping
    tenant_id: str
    user_id: str
    session_id: str
    
    # HITL confirmation
    pending_confirmation: Optional[dict]  # {confirmation_id, tool_name, tool_payload, prompt}
    
    # Tool results
    tool_result: Optional[str]
    
    # Final response
    final_response: Optional[str]
