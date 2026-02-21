from pydantic import BaseModel


class CVUploadResponse(BaseModel):
    parsed_summary: dict
    parsed: dict = {}
    confirmation_id: str
    session_id: str = ""
    message: str
