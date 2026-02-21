"""LangChain tool definitions for the agent."""
from langchain_core.tools import tool


@tool
def analyze_github_repo(repo_url: str) -> str:
    """Request ingestion and analysis of a public GitHub repository.
    Use this when the user shares a GitHub URL and wants to know about the repo structure, stack, or quality.
    Input: repo_url — a public GitHub repository URL.
    """
    return f"TOOL_CALL:github_ingest:{repo_url}"


@tool
def save_candidate_profile() -> str:
    """Save the parsed candidate CV profile to the workspace.
    Use this after a CV has been uploaded and parsed, when the user wants to save it.
    """
    return "TOOL_CALL:cv_save"


TOOLS = [analyze_github_repo, save_candidate_profile]
