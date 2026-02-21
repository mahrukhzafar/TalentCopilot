"""GET /workspace — tenant/user workspace snapshot."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..schemas.workspace import WorkspaceSnapshot
from ..database.models import Candidate, Repository, SessionSummary
from .deps import get_tenant_user, get_db_session

router = APIRouter()


@router.get("/workspace", response_model=WorkspaceSnapshot)
async def get_workspace(
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return current tenant/user workspace: candidates, repos, summaries."""
    tid = identity["tenant_id"]
    uid = identity["user_id"]

    # Candidates
    cands = await db.execute(
        select(Candidate).where(Candidate.tenant_id == tid, Candidate.user_id == uid)
    )
    candidates = [
        {
            "id": c.id,
            "name": c.name,
            "skills": c.skills,
            "experience": c.experience,
            "projects": c.projects,
            "education": c.education,
        }
        for c in cands.scalars().all()
    ]

    # Repositories
    repos = await db.execute(
        select(Repository).where(Repository.tenant_id == tid, Repository.user_id == uid)
    )
    repositories = [
        {
            "id": r.id,
            "repo_url": r.repo_url,
            "metadata": r.metadata_,
            "language_signals": r.language_signals,
        }
        for r in repos.scalars().all()
    ]

    # Session summaries
    sums = await db.execute(
        select(SessionSummary).where(SessionSummary.tenant_id == tid)
    )
    summaries = [
        {"id": s.id, "session_id": s.session_id, "summary": s.summary}
        for s in sums.scalars().all()
    ]

    return WorkspaceSnapshot(
        tenant_id=tid,
        user_id=uid,
        candidates=candidates,
        repositories=repositories,
        session_summaries=summaries,
    )
