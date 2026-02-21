"""TalentCopilot — FastAPI entry point."""
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .database.engine import init_db
from .database.seed import seed_defaults
from .api import chat, confirm, cv, github, jobs, workspace


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create tables + seed data. Shutdown: no-op."""
    await init_db()
    await seed_defaults()
    yield


app = FastAPI(
    title="TalentCopilot",
    description="AI recruiting assistant with HITL workflow",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(chat.router, tags=["Chat"])
app.include_router(confirm.router, tags=["Confirm"])
app.include_router(cv.router, tags=["CV"])
app.include_router(github.router, tags=["GitHub"])
app.include_router(jobs.router, tags=["Jobs"])
app.include_router(workspace.router, tags=["Workspace"])


@app.get("/health")
async def health():
    return {"status": "ok"}


# ── Serve Frontend ──────────────────────────────────────────────────
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "static")

# Mount static assets (CSS, JS)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
async def serve_index():
    """Serve the main HTML page."""
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
