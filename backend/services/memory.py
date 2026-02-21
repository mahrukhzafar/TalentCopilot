"""Memory service — message storage, windowing, and summarization."""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from openai import AsyncOpenAI

from ..config import get_settings
from ..database.models import Message, SessionSummary


SUMMARIZE_PROMPT = """Summarize the following conversation history into a concise summary that preserves key facts, decisions, and context. Focus on:
- What the user asked about
- What information was shared (candidate details, repo info)
- Any decisions made (confirmations approved/denied)
- Key facts mentioned

Previous summary (if any):
{previous_summary}

Messages to summarize:
{messages}

Provide a concise summary (3-5 sentences):"""


async def get_message_count(db: AsyncSession, session_id: str, tenant_id: str) -> int:
    """Count total messages in a session."""
    result = await db.execute(
        select(func.count(Message.id)).where(
            Message.session_id == session_id,
            Message.tenant_id == tenant_id,
        )
    )
    return result.scalar() or 0


async def get_recent_messages(db: AsyncSession, session_id: str, tenant_id: str, limit: int = 20) -> list[Message]:
    """Load the most recent N messages."""
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.tenant_id == tenant_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    messages = list(result.scalars().all())
    messages.reverse()  # Oldest first
    return messages


async def get_latest_summary(db: AsyncSession, session_id: str, tenant_id: str) -> SessionSummary | None:
    """Get the latest session summary."""
    result = await db.execute(
        select(SessionSummary)
        .where(SessionSummary.session_id == session_id, SessionSummary.tenant_id == tenant_id)
        .order_by(SessionSummary.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_messages_before(db: AsyncSession, session_id: str, tenant_id: str, before_message_id: str | None, limit: int = 50) -> list[Message]:
    """Get older messages that need summarization."""
    query = (
        select(Message)
        .where(Message.session_id == session_id, Message.tenant_id == tenant_id)
        .order_by(Message.created_at.asc())
    )
    result = await db.execute(query)
    all_msgs = list(result.scalars().all())

    if not before_message_id:
        return all_msgs[:limit]

    # Find the cutoff
    cutoff_idx = None
    for i, m in enumerate(all_msgs):
        if m.id == before_message_id:
            cutoff_idx = i
            break

    if cutoff_idx is not None:
        return all_msgs[cutoff_idx + 1:cutoff_idx + 1 + limit]
    return all_msgs[:limit]


async def summarize_messages(messages: list[Message], previous_summary: str = "") -> str:
    """Use LLM to summarize a batch of messages."""
    settings = get_settings()

    # Format messages for summarization
    msg_text = "\n".join(
        f"{m.role.upper()}: {m.content}" for m in messages
    )

    if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("sk-..."):
        # Fallback: simple concatenation-based summary
        key_parts = []
        for m in messages:
            if len(m.content) > 100:
                key_parts.append(f"{m.role}: {m.content[:150]}...")
            else:
                key_parts.append(f"{m.role}: {m.content}")
        summary = f"Previous: {previous_summary}\n" if previous_summary else ""
        summary += "Recent conversation: " + " | ".join(key_parts[-10:])
        return summary[:2000]

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a conversation summarizer. Be concise but preserve key facts."},
                {"role": "user", "content": SUMMARIZE_PROMPT.format(
                    previous_summary=previous_summary or "None",
                    messages=msg_text[:6000],
                )},
            ],
            temperature=0.0,
            max_tokens=500,
        )
        return response.choices[0].message.content
    except Exception:
        # Fallback on error
        return f"Summary of {len(messages)} messages. {previous_summary}"


async def maybe_summarize(db: AsyncSession, session_id: str, tenant_id: str, window_size: int = 20):
    """Check if summarization is needed and perform it.

    Called after each message. If total messages > window_size,
    summarize the older ones.
    """
    total = await get_message_count(db, session_id, tenant_id)
    if total <= window_size:
        return  # No summarization needed

    # Get existing summary
    existing_summary = await get_latest_summary(db, session_id, tenant_id)
    previous_summary = existing_summary.summary if existing_summary else ""
    last_summarized_id = existing_summary.up_to_message_id if existing_summary else None

    # Get all messages
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.tenant_id == tenant_id)
        .order_by(Message.created_at.asc())
    )
    all_msgs = list(result.scalars().all())

    # Find where to start summarizing
    start_idx = 0
    if last_summarized_id:
        for i, m in enumerate(all_msgs):
            if m.id == last_summarized_id:
                start_idx = i + 1
                break

    # Messages that need summarization (everything except the last window_size)
    cutoff = max(0, len(all_msgs) - window_size)
    to_summarize = all_msgs[start_idx:cutoff]

    if not to_summarize:
        return  # Nothing new to summarize

    # Summarize
    new_summary = await summarize_messages(to_summarize, previous_summary)
    last_msg_id = to_summarize[-1].id

    # Save summary
    summary_record = SessionSummary(
        session_id=session_id,
        tenant_id=tenant_id,
        summary=new_summary,
        up_to_message_id=last_msg_id,
    )
    db.add(summary_record)
    await db.commit()
