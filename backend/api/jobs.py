"""GET /jobs/{job_id} — check job status."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..schemas.job import JobStatus
from ..database.models import Job
from .deps import get_tenant_user, get_db_session

router = APIRouter()


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(
    job_id: str,
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return job status — tenant-scoped."""
    stmt = select(Job).where(
        Job.id == job_id,
        Job.tenant_id == identity["tenant_id"],
    )
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobStatus(
        job_id=job.id,
        job_type=job.job_type,
        status=job.status,
        result=job.result,
        error=job.error,
    )
