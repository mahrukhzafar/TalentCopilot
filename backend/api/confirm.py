"""POST /confirm — accept/deny a pending HITL confirmation."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from ..schemas.confirm import ConfirmRequest, ConfirmResponse
from ..database.models import Confirmation, Candidate, Job
from ..services.job_manager import start_ingestion_job
from .deps import get_tenant_user, get_db_session

router = APIRouter()


@router.post("/confirm", response_model=ConfirmResponse)
async def confirm(
    req: ConfirmRequest,
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Resolve a pending confirmation — approve saves data, deny skips."""
    # Fetch confirmation (tenant-scoped)
    conf = await db.get(Confirmation, req.confirmation_id)
    if not conf or conf.tenant_id != identity["tenant_id"]:
        raise HTTPException(status_code=404, detail="Confirmation not found")
    if conf.status != "pending":
        raise HTTPException(status_code=400, detail=f"Confirmation already {conf.status}")

    now = datetime.now(timezone.utc)
    job_id = None

    if req.approved:
        conf.status = "approved"
        conf.resolved_at = now

        if conf.tool_name == "cv_save":
            # Save candidate profile to workspace
            payload = conf.tool_payload or {}
            profile = payload.get("profile", {})
            candidate = Candidate(
                tenant_id=conf.tenant_id,
                user_id=conf.user_id,
                session_id=conf.session_id,
                name=profile.get("name"),
                contact_info=profile.get("contact_info"),
                skills=profile.get("skills"),
                experience=profile.get("experience"),
                projects=profile.get("projects"),
                education=profile.get("education"),
                raw_text=payload.get("raw_text", ""),
            )
            db.add(candidate)

        elif conf.tool_name == "github_ingest":
            # Create a job for async ingestion (Phase 3 will run the actual job)
            job = Job(
                tenant_id=conf.tenant_id,
                user_id=conf.user_id,
                confirmation_id=conf.id,
                job_type="github_ingest",
                status="queued",
            )
            db.add(job)
            await db.flush()
            job_id = job.id

        message = f"Confirmation approved. {'Candidate saved to workspace.' if conf.tool_name == 'cv_save' else 'Ingestion job queued.'}"
    else:
        conf.status = "denied"
        conf.resolved_at = now
        message = "Confirmation denied. No changes made."

    await db.commit()

    # Trigger background job if GitHub ingestion was approved
    if req.approved and conf.tool_name == "github_ingest" and job_id:
        start_ingestion_job(job_id)

    return ConfirmResponse(
        confirmation_id=conf.id,
        status=conf.status,
        message=message,
        job_id=job_id,
    )
