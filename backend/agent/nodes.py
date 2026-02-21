"""LangGraph node functions for the agent."""
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from ..config import get_settings
from .state import AgentState
from .tools import TOOLS


SYSTEM_PROMPT = """You are TalentCopilot, an AI recruiting assistant. You help recruiting teams by:
1. Answering questions about candidate CVs (experience, skills, projects)
2. Answering questions about GitHub repositories (structure, stack, quality)
3. Generating interview questions and evaluation notes

Context available to you:
- Session summary (older conversation context): {session_summary}
- Workspace context (candidate profiles + repo data): {workspace_context}

IMPORTANT RULES:
- If the user shares a GitHub URL and wants repo analysis, use the analyze_github_repo tool.
- If the user wants to save a candidate profile, use the save_candidate_profile tool.
- For normal questions, just answer directly using available context.
- Be concise and helpful.
- When asked about a candidate, use the workspace context.
- When asked about a repo, use the workspace context.
"""


def _get_llm():
    settings = get_settings()
    return ChatOpenAI(
        model="gpt-4o-mini",
        api_key=settings.OPENAI_API_KEY,
        temperature=0.3,
    )


async def conversation_node(state: AgentState) -> dict:
    """Entry node: prepare context and pass to LLM for tool decision."""
    # Build system message with context
    system_content = SYSTEM_PROMPT.format(
        session_summary=state.get("session_summary", "None"),
        workspace_context=state.get("workspace_context", "None"),
    )

    # Pass through to tool_decision node which does the actual LLM call
    messages = state["messages"]
    return {"messages": messages}


async def tool_decision_node(state: AgentState) -> dict:
    """LLM decides: respond directly or call a tool."""
    settings = get_settings()
    
    # Build system message
    system_content = SYSTEM_PROMPT.format(
        session_summary=state.get("session_summary", "None"),
        workspace_context=state.get("workspace_context", "None"),
    )
    
    messages = [SystemMessage(content=system_content)] + list(state["messages"])
    
    # Check if we have a valid API key
    if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("sk-..."):
        # Fallback: no LLM available, respond with context
        workspace = state.get("workspace_context", "")
        if workspace and workspace != "None":
            reply = f"I have the following workspace context available:\n\n{workspace[:2000]}\n\nPlease set a valid OPENAI_API_KEY in .env for full AI capabilities."
        else:
            reply = "I'm TalentCopilot. Please set a valid OPENAI_API_KEY in .env to enable AI chat. I can still process CV uploads and GitHub ingestion via the API endpoints."
        return {
            "final_response": reply,
            "pending_confirmation": None,
        }
    
    llm = _get_llm().bind_tools(TOOLS)
    response = await llm.ainvoke(messages)
    
    # Check if LLM wants to call a tool
    if response.tool_calls:
        tool_call = response.tool_calls[0]
        tool_name = tool_call["name"]
        tool_args = tool_call.get("args", {})
        
        if tool_name == "analyze_github_repo":
            repo_url = tool_args.get("repo_url", "")
            return {
                "pending_confirmation": {
                    "tool_name": "github_ingest",
                    "tool_payload": {"repo_url": repo_url},
                    "prompt": f"Would you like me to crawl this repository: {repo_url}? (yes/no)",
                },
                "final_response": None,
            }
        elif tool_name == "save_candidate_profile":
            return {
                "pending_confirmation": {
                    "tool_name": "cv_save",
                    "tool_payload": {},
                    "prompt": "Do you want me to save this candidate profile to the workspace? (yes/no)",
                },
                "final_response": None,
            }
    
    # Direct response (no tool needed)
    return {
        "final_response": response.content,
        "pending_confirmation": None,
    }


async def confirmation_pending_node(state: AgentState) -> dict:
    """Create confirmation record and halt — return prompt to user."""
    pending = state.get("pending_confirmation")
    if not pending:
        return {"final_response": "No confirmation pending.", "pending_confirmation": None}
    
    # The actual confirmation creation happens in the /chat endpoint
    # This node just prepares the response
    return {
        "final_response": pending.get("prompt", "Please confirm the pending action."),
    }


async def response_generation_node(state: AgentState) -> dict:
    """Generate final response (may incorporate tool results)."""
    tool_result = state.get("tool_result")
    
    if tool_result:
        settings = get_settings()
        if settings.OPENAI_API_KEY and not settings.OPENAI_API_KEY.startswith("sk-..."):
            # Use LLM to generate natural response incorporating tool result
            system_content = SYSTEM_PROMPT.format(
                session_summary=state.get("session_summary", "None"),
                workspace_context=state.get("workspace_context", "None"),
            )
            messages = [SystemMessage(content=system_content)] + list(state["messages"])
            messages.append(HumanMessage(content=f"[Tool result]: {tool_result}"))
            
            llm = _get_llm()
            response = await llm.ainvoke(messages)
            return {"final_response": response.content}
        else:
            return {"final_response": f"Action completed. {tool_result}"}
    
    # If no tool result, final_response should already be set
    return {}
