# TalentCopilot — Demo Video Script

> **Follow this step-by-step while screen recording.**
> Each step tells you exactly what to do on the UI and what to say/show.

---

## Before You Start

1. **Delete the database** for a fresh start:
   ```
   del talentcopilot.db
   ```
2. **Start the server**:
   ```
   python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
   ```
3. **Open the browser** at: `http://localhost:8000`
4. **Have your resume PDF ready** (on Desktop or easy to find)
5. **Have these GitHub URLs copied** somewhere:
   - `https://github.com/TahoorBR/AI-TA`
   - `https://github.com/TahoorBR/LegalAdvisor`

---

## SCENE 1 — First Look (10 seconds)

**What to show:** The full UI in the browser.

- The page loads with the **Welcome to TalentCopilot** screen
- Point out the 3-panel layout:
  - **Left sidebar** — CV upload, GitHub ingest, quick prompts
  - **Center** — Chat area with welcome message
  - **Right sidebar** — Workspace (empty for now)
- The top bar shows **Alice — Tenant A** selected and a green **Connected** dot

---

## SCENE 2 — Upload CV + HITL Approval (30 seconds)

**What to do:**

1. In the **left sidebar**, click the **Upload CV** drop zone (or drag your resume PDF onto it)
2. Select your resume file
3. **Wait** — the system parses the CV with AI and shows an **approval banner** in the chat area:
   > ⚠️ "Action Requires Your Approval"
   > It shows the parsed candidate profile (name, skills, experience, etc.)
4. **Click the green "Approve" button**
5. A toast notification confirms the candidate was saved
6. The **right sidebar (Workspace)** now shows your candidate profile with name, skills, etc.

**What this demonstrates:** CV parsing with OpenAI + **HITL confirmation gating** — the system cannot save data without your explicit approval.

---

## SCENE 3 — Deny a CV (15 seconds)

**What to do:**

1. Upload the **same resume again** (or a different one)
2. When the approval banner appears, **click the red "Deny" button**
3. Notice: nothing changes in the workspace — the denied CV is discarded

**What this demonstrates:** HITL deny flow — no side effects when user rejects.

---

## SCENE 4 — GitHub Repo Ingestion (40 seconds)

**What to do:**

1. In the **left sidebar**, find the **"Ingest GitHub Repo"** section
2. Paste the first URL: `https://github.com/TahoorBR/AI-TA`
3. Click **"Ingest"** (or press Enter)
4. An **approval banner** appears asking if you want to crawl this repository
5. **Click "Approve"**
6. A toast says "Ingestion job queued" — the **Active Jobs** section appears in the left sidebar showing the job as **running**
7. **Wait** for the job to finish (10-20 seconds) — it will turn to **succeeded** with a ✓
8. The **Workspace** panel on the right now shows the repository

**Now ingest a second repo:**

9. Paste: `https://github.com/TahoorBR/LegalAdvisor`
10. Click **"Ingest"** → **Approve** → wait for job to succeed
11. Workspace now shows **1 candidate + 2 repositories**

**What this demonstrates:** GitHub ingestion with **HITL gating** + **background job execution** (non-blocking, with status tracking).

---

## SCENE 5 — Chat with the AI Agent (60 seconds)

**What to do:** Type each message in the chat input and press Enter. Wait for the agent's response before sending the next.

1. **Type:** `What candidates do I have in my workspace?`
   - Agent lists your parsed candidate with skills

2. **Type:** `What repositories have been ingested?`
   - Agent lists both repos with descriptions and tech stacks

3. **Type:** `Compare the candidate's skills with the tech stacks in the repositories`
   - Agent does a skill-to-repo match analysis

4. **Type:** `Based on this, what interview questions would you suggest?`
   - Agent generates tailored interview questions

5. **Type:** `Summarize everything you know about my workspace`
   - Agent gives a full summary of candidates + repos

**What this demonstrates:** LangChain + **LangGraph agent** with full workspace context, multi-turn conversation with **persistent memory**.

---

## SCENE 6 — Quick Prompts (10 seconds)

**What to do:**

1. In the left sidebar, click **"📋 View my candidates"** quick prompt button
2. Agent responds with the workspace candidates
3. Click **"🔍 View my repos"**
4. Agent responds with the repositories

**What this demonstrates:** Convenient quick actions for common queries.

---

## SCENE 7 — Multi-Tenant Isolation (30 seconds)

**What to do:**

1. In the **top bar**, switch the dropdown from **"Alice — Tenant A"** to **"Bob — Tenant B"**
2. The chat clears, workspace clears — Bob starts fresh
3. **Type:** `What candidates do I have?`
   - Agent says: **no candidates** (Alice's data is NOT visible)
4. **Type:** `What repos have been ingested?`
   - Agent says: **no repositories**
5. Click the **Workspace refresh** button on the right — it shows empty
6. **Switch back to Alice** — her candidates and repos reappear

**What this demonstrates:** Complete **multi-tenant data isolation** — Bob cannot see Alice's data, enforced end-to-end.

---

## SCENE 8 — Memory Windowing & Summarization (40 seconds)

**What to do:** (still as Alice)

Send several quick messages in a row to build up conversation history:

1. `I'm looking for a machine learning engineer`
2. `They should know PyTorch and TensorFlow`
3. `NLP experience is important`
4. `Must have 3+ years of Python experience`
5. `Docker and Kubernetes knowledge required`
6. `Experience with AWS SageMaker preferred`
7. `Should understand MLOps and model deployment`
8. `Strong communication skills needed`
9. `Agile methodology experience required`
10. `Experience with data pipelines is helpful`
11. `Must know SQL and NoSQL databases`
12. `Git workflow and code review experience`
13. `Minimum Master's degree in CS or related field`
14. `Can you summarize all the requirements I've listed?`

The agent should correctly recall **all** the requirements you mentioned, even older ones — because the memory system **summarizes earlier messages** instead of losing them.

**What this demonstrates:** **Memory management** — windowing keeps recent messages and summarizes older ones, so the agent stays consistent even in long conversations.

---

## SCENE 9 — Workspace Panel (10 seconds)

**What to do:**

1. Click the **"Refresh"** button in the right **Workspace** panel
2. Show the full workspace state: candidates, repositories, and session summaries count
3. Expand a candidate to see their full parsed profile
4. Expand a repository to see its metadata

**What this demonstrates:** The workspace is the source of truth for all ingested data.

---

## SCENE 10 — Wrap Up (10 seconds)

**What to say/show:**

> "In this demo we covered:
> - CV parsing with AI and HITL approval/deny
> - GitHub repo ingestion with background jobs
> - Conversational AI agent with full workspace context
> - Multi-tenant isolation (Alice vs Bob)
> - Memory management with windowing and summarization
> - All built with FastAPI, LangChain, LangGraph, and a custom HTML/CSS/JS frontend"

---

## Total Demo Time: ~4-5 minutes

## Features Covered (matches all Acceptance Tests)

| # | Acceptance Test | Scene |
|---|----------------|-------|
| 1 | Upload CV → parse → approve → candidate visible | Scene 2 |
| 2 | GitHub URL → confirm → job → repo answerable in chat | Scene 4 + 5 |
| 3 | Deny confirmation → no side effects | Scene 3 |
| 4 | Tenant B cannot access Tenant A data | Scene 7 |
| 5 | Long conversation → summarized; assistant stays consistent | Scene 8 |

## Extra Features Shown

- HITL gating (approve/deny with visual banners)
- Background job tracking with status updates
- Quick prompt shortcuts
- Full workspace viewer
- Real-time health status indicator
