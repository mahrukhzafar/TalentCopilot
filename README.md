# TalentCopilot — AI Recruiting Assistant

An AI-powered recruiting assistant built with **FastAPI**, **LangGraph**, and a custom **HTML/CSS/JS** frontend. Features multi-tenant isolation, human-in-the-loop (HITL) confirmations, CV parsing, GitHub repo ingestion, and conversation memory management.

---

## Architecture

```
Browser (HTML/CSS/JS)  ──HTTP──▶  FastAPI (8000)  ──▶  SQLite (async, WAL)
                                       │
                           ┌───────────┼───────────┐
                           ▼           ▼           ▼
                     LangGraph     OpenAI      GitHub API
                     (Agent)     (gpt-4o-mini)  (httpx)
```

### Key Components

| Component | Technology | Purpose |
|---|---|---|
| Backend API | FastAPI + Uvicorn | REST endpoints, static file serving, CORS |
| Agent | LangGraph + LangChain | 5-node state machine with tool calling |
| Database | SQLite + aiosqlite + SQLAlchemy 2.0 | Async ORM, WAL mode for concurrency |
| CV Parser | pdfplumber + python-docx + OpenAI | Text extraction + LLM structuring |
| GitHub Ingestion | httpx + tenacity + git clone fallback | Repo metadata, README, file tree, code extracts |
| Memory | Windowing + Summarization | Keeps recent N messages + summarizes older ones |
| Frontend | HTML / CSS / JavaScript | Dark-theme 3-panel UI served as static files |

---

## Setup

### Prerequisites
- Python 3.11+
- OpenAI API key
- (Optional) GitHub token for higher API rate limits

### Installation

```bash
cd talentcopilot

# Create virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux

# Install dependencies
pip install fastapi uvicorn[standard] sqlalchemy[asyncio] aiosqlite \
    pydantic-settings langchain langchain-openai langgraph \
    pdfplumber python-docx httpx tenacity openai

# Create .env from example
copy .env.example .env       # then fill in your keys
```

### Running

```bash
python -m uvicorn backend.main:app --port 8000 --reload
```

Open **http://localhost:8000** in your browser. The frontend is served automatically by FastAPI.

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/chat` | Chat with the AI agent |
| POST | `/upload/cv` | Upload and parse a CV (PDF/DOCX) |
| POST | `/ingest/github` | Request GitHub repo ingestion |
| POST | `/confirm` | Approve or deny a HITL confirmation |
| GET | `/jobs/{job_id}` | Poll background job status |
| GET | `/workspace` | Get tenant/user workspace snapshot |

### Headers (Multi-Tenant)
All endpoints require:
- `x-tenant-id`: Tenant identifier (e.g., `tenant-a-0001`)
- `x-user-id`: User identifier (e.g., `user-a-0001`)

---

## Example Flows

### 1. CV Upload → Approve → Workspace
```bash
# Upload CV
curl -X POST http://localhost:8000/upload/cv \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001" \
  -F "file=@resume.pdf"

# Approve (use confirmation_id from response)
curl -X POST http://localhost:8000/confirm \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001" \
  -H "Content-Type: application/json" \
  -d '{"confirmation_id": "...", "approved": true}'

# Check workspace
curl http://localhost:8000/workspace \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001"
```

### 2. GitHub Ingestion → Job Polling
```bash
# Request ingestion
curl -X POST http://localhost:8000/ingest/github \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001" \
  -H "Content-Type: application/json" \
  -d '{"repo_url": "https://github.com/pallets/flask"}'

# Approve, then poll job
curl http://localhost:8000/jobs/{job_id} \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001"
```

### 3. Chat with Agent
```bash
curl -X POST http://localhost:8000/chat \
  -H "x-tenant-id: tenant-a-0001" -H "x-user-id: user-a-0001" \
  -H "Content-Type: application/json" \
  -d '{"message": "What candidates do I have?"}'
```

---

## Multi-Tenant Isolation

- Every DB record is scoped by `tenant_id`
- All queries filter by tenant, ensuring Tenant A never sees Tenant B's data
- Pre-seeded test tenants:
  - **Alice**: `tenant-a-0001` / `user-a-0001`
  - **Bob**: `tenant-b-0002` / `user-b-0002`

---

## Memory Management

- **Window size**: Configurable via `MEMORY_WINDOW_SIZE` (default: 20 messages)
- When message count exceeds the window, older messages are summarized
- Summaries are stored in `session_summaries` table
- Chat context = latest summary + recent window messages + workspace data

---

## Project Structure

```
talentcopilot/
├── backend/
│   ├── __init__.py
│   ├── main.py               # FastAPI app with lifespan, serves frontend
│   ├── config.py              # Settings from .env
│   ├── database/
│   │   ├── engine.py          # Async SQLAlchemy engine
│   │   ├── models.py          # 9 ORM models
│   │   └── seed.py            # Test data seeding
│   ├── api/
│   │   ├── deps.py            # Dependency injection
│   │   ├── chat.py            # POST /chat
│   │   ├── confirm.py         # POST /confirm
│   │   ├── cv.py              # POST /upload/cv
│   │   ├── github.py          # POST /ingest/github
│   │   ├── jobs.py            # GET /jobs/{id}
│   │   └── workspace.py       # GET /workspace
│   ├── services/
│   │   ├── cv_parser.py       # CV text extraction + LLM parsing
│   │   ├── github_ingestion.py # GitHub repo crawling + git clone fallback
│   │   ├── job_manager.py     # Background job execution
│   │   └── memory.py          # Windowing + summarization
│   ├── agent/
│   │   ├── state.py           # AgentState TypedDict
│   │   ├── tools.py           # LangChain tools
│   │   ├── nodes.py           # Graph nodes
│   │   └── graph.py           # StateGraph compilation
│   └── schemas/               # Pydantic request/response models
│       ├── chat.py
│       ├── confirm.py
│       ├── cv.py
│       ├── github.py
│       ├── job.py
│       └── workspace.py
├── frontend/
│   └── static/
│       ├── index.html         # 3-panel dark-theme UI
│       ├── styles.css         # Design system
│       └── app.js             # Client-side logic
├── .env.example
├── .gitignore
└── README.md
```
