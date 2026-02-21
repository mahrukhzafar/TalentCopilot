from pydantic import BaseModel


class ConfirmRequest(BaseModel):
    confirmation_id: str
    approved: bool  # True = yes, False = no


class ConfirmResponse(BaseModel):
    confirmation_id: str
    status: str  # "approved" | "denied"
    message: str
    job_id: str | None = None  # If a job was created (e.g., github ingestion)
