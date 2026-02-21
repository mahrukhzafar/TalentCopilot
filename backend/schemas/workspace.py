from pydantic import BaseModel
from typing import Optional


class WorkspaceSnapshot(BaseModel):
    tenant_id: str
    user_id: str
    candidates: list[dict]
    repositories: list[dict]
    session_summaries: list[dict]
