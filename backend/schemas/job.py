from pydantic import BaseModel
from typing import Optional


class JobStatus(BaseModel):
    job_id: str
    job_type: str
    status: str  # "queued" | "running" | "succeeded" | "failed"
    result: Optional[dict] = None
    error: Optional[str] = None
