"""POST /ingest/github — create HITL confirmation for repo ingestion."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from ..schemas.github import GithubIngestRequest, GithubIngestResponse
from ..database.models import Confirmation
from .deps import get_tenant_user, get_db_session, ensure_session
import re

router = APIRouter()


def _validate_github_url(url: str) -> bool:
    return bool(re.search(r"(?:github\.com/)?([^/\s]+)/([^/\s?#]+)", url))


@router.post("/ingest/github", response_model=GithubIngestResponse)
async def ingest_github(
    req: GithubIngestRequest,
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Create a pending confirmation for GitHub repo ingestion (HITL gate)."""
    if not _validate_github_url(req.repo_url):
        raise HTTPException(status_code=400, detail="Invalid GitHub repository URL")

    # Ensure session exists
    real_session_id = await ensure_session(db, identity["tenant_id"], identity["user_id"], req.session_id)

    # Create HITL confirmation
    confirmation = Confirmation(
        tenant_id=identity["tenant_id"],
        user_id=identity["user_id"],
        session_id=real_session_id,
        tool_name="github_ingest",
        tool_payload={"repo_url": req.repo_url},
        status="pending",
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    return GithubIngestResponse(
        message=f"Would you like me to crawl this repository: {req.repo_url}? (approve via POST /confirm)",
        confirmation_id=confirmation.id,
        session_id=real_session_id,
    )
