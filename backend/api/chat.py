"""POST /chat — main chat endpoint using LangGraph agent."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from langchain_core.messages import HumanMessage, AIMessage

from ..schemas.chat import ChatRequest, ChatResponse
from ..database.models import Message, Candidate, Repository
from ..agent.graph import agent_graph
from ..services.memory import get_recent_messages, get_latest_summary, maybe_summarize
from ..config import get_settings
from .deps import get_tenant_user, get_db_session, ensure_session

router = APIRouter()


async def _build_workspace_context(db: AsyncSession, tenant_id: str, user_id: str) -> str:
    """Build workspace context string from candidates and repos."""
    parts = []

    # Candidates
    result = await db.execute(
        select(Candidate).where(Candidate.tenant_id == tenant_id, Candidate.user_id == user_id)
    )
    candidates = result.scalars().all()
    if candidates:
        parts.append("=== CANDIDATE PROFILES ===")
        for c in candidates:
            parts.append(f"Name: {c.name}")
            parts.append(f"Skills: {c.skills}")
            parts.append(f"Experience: {c.experience}")
            parts.append(f"Projects: {c.projects}")
            parts.append(f"Education: {c.education}")
            parts.append("---")

    # Repositories
    result = await db.execute(
        select(Repository).where(Repository.tenant_id == tenant_id, Repository.user_id == user_id)
    )
    repos = result.scalars().all()
    if repos:
        parts.append("=== REPOSITORIES ===")
        for r in repos:
            parts.append(f"Repo: {r.repo_url}")
            parts.append(f"Metadata: {r.metadata_}")
            parts.append(f"Languages: {r.language_signals}")
            if r.readme:
                parts.append(f"README (first 2000 chars): {r.readme[:2000]}")
            if r.code_extracts:
                for extract in r.code_extracts[:5]:
                    parts.append(f"File: {extract.get('path', '?')}")
                    parts.append(f"Content: {extract.get('content', '')[:1000]}")
            parts.append("---")

    return "\n".join(parts) if parts else "No workspace data yet."


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Chat endpoint — runs LangGraph agent, returns response or HITL prompt."""
    tenant_id = identity["tenant_id"]
    user_id = identity["user_id"]
    settings = get_settings()

    # Get or create session
    session_id = await ensure_session(db, tenant_id, user_id, req.session_id)

    # Save user message to DB
    user_msg = Message(
        session_id=session_id,
        tenant_id=tenant_id,
        role="user",
        content=req.message,
    )
    db.add(user_msg)
    await db.commit()

    # Memory windowing: summarize if needed
    await maybe_summarize(db, session_id, tenant_id, window_size=settings.MEMORY_WINDOW_SIZE)

    # Load context using memory service
    recent_msgs = await get_recent_messages(db, session_id, tenant_id, limit=settings.MEMORY_WINDOW_SIZE)
    summary_record = await get_latest_summary(db, session_id, tenant_id)
    session_summary = summary_record.summary if summary_record else ""
    workspace_context = await _build_workspace_context(db, tenant_id, user_id)

    # Build LangChain message list from DB messages
    lc_messages = []
    for m in recent_msgs:
        if m.role == "user":
            lc_messages.append(HumanMessage(content=m.content))
        elif m.role == "assistant":
            lc_messages.append(AIMessage(content=m.content))

    # Run agent graph
    initial_state = {
        "messages": lc_messages,
        "session_summary": session_summary,
        "workspace_context": workspace_context,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "session_id": session_id,
        "pending_confirmation": None,
        "tool_result": None,
        "final_response": None,
    }

    result = await agent_graph.ainvoke(initial_state)

    # Check if HITL confirmation is needed
    pending = result.get("pending_confirmation")
    confirmation_data = None

    if pending and pending.get("tool_name"):
        # Create confirmation record in DB
        confirmation = Confirmation(
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
            tool_name=pending["tool_name"],
            tool_payload=pending.get("tool_payload", {}),
            status="pending",
        )
        db.add(confirmation)
        await db.commit()
        await db.refresh(confirmation)

        confirmation_data = {
            "id": confirmation.id,
            "tool_name": confirmation.tool_name,
            "prompt": pending.get("prompt", "Please confirm this action."),
        }

    reply = result.get("final_response", "I'm sorry, I couldn't generate a response.")

    # Save assistant message to DB
    assistant_msg = Message(
        session_id=session_id,
        tenant_id=tenant_id,
        role="assistant",
        content=reply,
    )
    db.add(assistant_msg)
    await db.commit()

    return ChatResponse(
        reply=reply,
        session_id=session_id,
        confirmation_pending=confirmation_data,
    )
