"""Dependency injection helpers for API routes."""
from fastapi import Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from ..database.engine import get_db
from ..database.models import Session as DBSession


async def get_tenant_user(
    x_tenant_id: str = Header(..., description="Tenant ID"),
    x_user_id: str = Header(..., description="User ID"),
) -> dict:
    """Extract tenant_id and user_id from request headers."""
    if not x_tenant_id or not x_user_id:
        raise HTTPException(status_code=400, detail="Missing tenant or user headers")
    return {"tenant_id": x_tenant_id, "user_id": x_user_id}


async def get_db_session() -> AsyncSession:
    """Yield a database session."""
    async for session in get_db():
        yield session


async def ensure_session(db: AsyncSession, tenant_id: str, user_id: str, session_id: str | None) -> str:
    """Get existing session or create a new one. Returns session_id."""
    if session_id:
        existing = await db.get(DBSession, session_id)
        if existing and existing.tenant_id == tenant_id:
            return session_id
    # Create new
    new_session = DBSession(tenant_id=tenant_id, user_id=user_id)
    db.add(new_session)
    await db.flush()
    return new_session.id
