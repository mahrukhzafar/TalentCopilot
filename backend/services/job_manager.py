"""Job Manager — run long-running tasks in background, track status in DB."""
import asyncio
import traceback
from datetime import datetime, timezone
from sqlalchemy import select
from ..database.engine import async_session_factory
from ..database.models import Job, Repository, Confirmation
from ..services.github_ingestion import ingest_repo


async def run_github_ingestion_job(job_id: str):
    """Execute GitHub ingestion and update job status in DB."""
    async with async_session_factory() as db:
        # Load job
        job = await db.get(Job, job_id)
        if not job:
            return

        job.status = "running"
        job.updated_at = datetime.now(timezone.utc)
        await db.commit()

        try:
            # Get repo_url from confirmation payload
            conf = await db.get(Confirmation, job.confirmation_id)
            if not conf:
                raise ValueError("Confirmation not found for job")

            repo_url = (conf.tool_payload or {}).get("repo_url", "")
            if not repo_url:
                raise ValueError("No repo_url in confirmation payload")

            # Check idempotency — skip if already ingested for this tenant
            existing = await db.execute(
                select(Repository).where(
                    Repository.tenant_id == job.tenant_id,
                    Repository.repo_url == repo_url,
                )
            )
            existing_repo = existing.scalar_one_or_none()

            # Run ingestion
            result = await ingest_repo(repo_url)

            if existing_repo:
                # Update existing
                existing_repo.metadata_ = result["metadata"]
                existing_repo.readme = result["readme"]
                existing_repo.file_tree = result["file_tree"]
                existing_repo.code_extracts = result["code_extracts"]
                existing_repo.language_signals = result["language_signals"]
            else:
                # Create new
                repo = Repository(
                    tenant_id=job.tenant_id,
                    user_id=job.user_id,
                    repo_url=repo_url,
                    metadata_=result["metadata"],
                    readme=result["readme"],
                    file_tree=result["file_tree"],
                    code_extracts=result["code_extracts"],
                    language_signals=result["language_signals"],
                )
                db.add(repo)

            job.status = "succeeded"
            job.result = {
                "repo_url": repo_url,
                "files_indexed": len(result.get("code_extracts", [])),
                "languages": result.get("language_signals", {}),
            }
            job.updated_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as e:
            job.status = "failed"
            job.error = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
            job.updated_at = datetime.now(timezone.utc)
            await db.commit()


def start_ingestion_job(job_id: str):
    """Fire-and-forget: schedule the ingestion coroutine on the running event loop."""
    loop = asyncio.get_running_loop()
    loop.create_task(run_github_ingestion_job(job_id))
