"""POST /upload/cv — upload and parse a CV, create HITL confirmation."""
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from ..schemas.cv import CVUploadResponse
from ..database.models import Confirmation
from ..services.cv_parser import parse_cv
from .deps import get_tenant_user, get_db_session, ensure_session

router = APIRouter()


@router.post("/upload/cv", response_model=CVUploadResponse)
async def upload_cv(
    file: UploadFile = File(...),
    session_id: str = "default-session",
    identity: dict = Depends(get_tenant_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Parse CV and create a pending confirmation for saving to workspace."""
    # Validate file type
    filename = file.filename or "unknown"
    if not filename.lower().endswith((".pdf", ".docx")):
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported.")

    # Read file bytes
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Empty file uploaded.")

    # Parse CV
    try:
        profile = await parse_cv(file_bytes, filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CV parsing failed: {str(e)}")

    # Separate raw text from the summary returned to user
    raw_text = profile.pop("_raw_text", "")
    profile.pop("_raw_llm_response", None)

    # Ensure session exists
    real_session_id = await ensure_session(db, identity["tenant_id"], identity["user_id"], session_id)

    # Create pending confirmation (HITL gate)
    confirmation = Confirmation(
        tenant_id=identity["tenant_id"],
        user_id=identity["user_id"],
        session_id=real_session_id,
        tool_name="cv_save",
        tool_payload={
            "profile": profile,
            "raw_text": raw_text,
            "filename": filename,
        },
        status="pending",
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    return CVUploadResponse(
        parsed_summary=profile,
        parsed=profile,
        confirmation_id=confirmation.id,
        session_id=real_session_id,
        message="CV parsed successfully. Do you want me to save this candidate profile to the workspace? (approve via POST /confirm)",
    )
