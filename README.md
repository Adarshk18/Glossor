# Glossor

A **document agent**. Upload a PDF, Glossor reads it, and you ask questions grounded in the file.

A *gloss* is a note written in the margin of a manuscript to explain the text. A **glossor** is the agent that writes those glosses.

## Stack

- **Frontend** — Next.js 16 (App Router) + Tailwind
- **Backend** — FastAPI, SQLAlchemy, Alembic
- **Postgres** — users, documents, chat history
- **Claude** (`claude-opus-5-5`) — the only AI service. Uploaded PDFs go to Anthropic's Files API; for every question Claude reads the whole PDF (text and page images, so scans, charts and tables count) and cites the pages it used. Prompt caching makes follow-up questions cheap.

## Prerequisites

- Docker Desktop (Postgres)
- Python 3.12
- Node.js 20+
- An Anthropic API key with credits

## Run locally

### 1. Database

```bash
docker compose up -d --remove-orphans
```

Postgres is on **5650**. (`--remove-orphans` also removes the old Qdrant container if you ran an earlier version.)

### 2. Backend

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then set SECRET_KEY and ANTHROPIC_API_KEY (see below)
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs · Health (shows the Claude model): http://localhost:8000/health

Key settings in `backend/.env`:

| Setting | What it does |
| --- | --- |
| `ANTHROPIC_API_KEY` | Required. Used for PDF uploads (Files API) and every answer |
| `ANTHROPIC_CHAT_MODEL`, `ANTHROPIC_EFFORT` | Claude model (default `claude-opus-5-5`) and effort (`low` to `max`, default `medium`) |
| `ANTHROPIC_REFUSAL_FALLBACK` | `true` (default): if Claude declines a question, it is retried on another Claude model |

Old `OPENAI_*`, `GROQ_*`, `CHAT_PROVIDERS`, `EMBEDDING_*` and `QDRANT_*` lines in an existing `.env` are ignored and can be deleted.

### 3. Frontend

```bash
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000 — sign up, upload a PDF, ask a question.

## Tests

```bash
cd backend
venv\Scripts\python -m pytest -q          # unit tests, no services or API keys needed
venv\Scripts\python scripts\smoke_test.py  # end to end against the running API (makes real Claude calls)
```

## How it works

1. Sign up / log in (JWT).
2. Upload a PDF (max 20 MB, up to 600 pages, not password-protected). In the background the backend checks it and uploads it to Anthropic's Files API; the document is **Ready** once Claude has its copy.
3. Each question goes to Claude with the whole PDF (by file id), the conversation so far, and citations on. Answers stream over SSE and list the pages they cite as sources.
4. Cost: the PDF counts as input tokens on every question (roughly 1,500–3,000 text tokens plus up to about 1,600 image tokens per page). Prompt caching stores the PDF for 5 minutes (refreshed by each question): the first read costs $5 per million tokens on `claude-opus-5-5`, repeat reads $0.20 instead of the $4 input price. Rough figures for a 20-page PDF on `claude-opus-5-5`: $0.30–0.46 for the first question, then 1–2¢ per question while the cache is warm.
5. In the chat:
   - **Edit** one of your questions and send it again: that question and everything after it are replaced.
   - **Tag** any earlier question or answer, then ask about it: Claude answers about the tagged message specifically.
   - **Retry** the last answer, **Stop** an answer while it is being written, **Copy** any message.
   - **New chat** starts an empty thread; **History** reopens a saved one (with its cited pages) or deletes it.
6. Deleting a document deletes Claude's copy too.

Documents uploaded with an older version (vector search) are marked failed by the migration: upload them again.

How it is built, in 3 pages: `docs/Glossor-Implementation-Brief.pdf` (build it with `backend\venv\Scripts\python docs\build_implementation_brief.py`)  
Interview-depth writeup: `docs/Glossor-Interview-Guide.pdf`  
Free public deploy: `docs/DEPLOY.md`

## API surface

| Method | Path | Notes |
| --- | --- | --- |
| `POST` | `/auth/signup` | Returns a bearer token |
| `POST` | `/auth/login` | Returns a bearer token |
| `GET` | `/auth/me` | Current user |
| `POST` | `/documents/upload` | PDF only |
| `GET` | `/documents` | List yours |
| `GET` | `/documents/{id}` | Status + errors |
| `DELETE` | `/documents/{id}` | Local file, Claude's copy, record |
| `POST` | `/chat/{id}` | Non-streaming answer |
| `POST` | `/chat/{id}/stream` | SSE (`start` with the saved question's id, `status`, `token`, `done` with the saved answer's id and cited pages, `error`) |
| `GET` | `/chat/{id}/conversations` | Threads for a file |
| `GET` | `/chat/{id}/history/{conversation_id}` | Messages, with each answer's cited pages and each question's tag |
| `DELETE` | `/chat/{id}/conversations/{conversation_id}` | Delete a thread |

Both chat endpoints take `{"question", "conversation_id", "edit_message_id", "reply_to_message_id"}`. `edit_message_id` replaces that earlier question and everything after it; `reply_to_message_id` tags an earlier question or answer in the same conversation. Either one needs `conversation_id`.
