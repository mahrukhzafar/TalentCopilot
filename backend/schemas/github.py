from pydantic import BaseModel


class GithubIngestRequest(BaseModel):
    repo_url: str
    session_id: str = "default-session"


class GithubIngestResponse(BaseModel):
    message: str
    confirmation_id: str
    session_id: str = ""
