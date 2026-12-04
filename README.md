# Glossor

A **document agent**. Upload a PDF, Glossor reads it, and you ask questions grounded in the file.

A *gloss* is a note written in the margin of a manuscript to explain the text. A **glossor** is the agent that writes those glosses.

## Stack

- **Frontend** — Next.js 16 (App Router) + Tailwind
- **Backend** — FastAPI, SQLAlchemy, Alembic
- **Postgres** — users, documents, chunks, chat history
- **Qdrant** — vector search over document chunk embeddings
- **Chat** — OpenAI (`gpt-4o-mini`), Anthropic Claude (`claude-opus-5-5`) and Groq (`openai/gpt-oss-120b`), tried in the order set by `CHAT_PROVIDERS`; providers without a key are skipped, and if one fails mid-question the next one finishes it
- **Embeddings** — OpenAI `text-embedding-3-small`, or a free local CPU model (`BAAI/bge-small-en-v1.5` via fastembed) with `EMBEDDING_PROVIDER=local`

## Prerequisites

- Docker Desktop (Postgres + Qdrant)
- Python 3.12
- Node.js 20+
- At least one chat key: Anthropic, OpenAI or Groq
- For embeddings, either an OpenAI key with credits, or nothing at all with `EMBEDDING_PROVIDER=local`

## Run locally

### 1. Databases

```bash
docker compose up -d
```

Postgres is on **5650**, Qdrant on **6333**.

### 2. Backend

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then set SECRET_KEY and your API keys (see below)
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs · Health (shows active providers): http://localhost:8000/health

Key settings in `backend/.env`:

| Setting | What it does |
| --- | --- |
| `CHAT_PROVIDERS` | Order to try chat providers, e.g. `anthropic,groq,openai` |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY` | Leave a key empty to skip that provider |
| `ANTHROPIC_CHAT_MODEL`, `ANTHROPIC_EFFORT` | Claude model (default `claude-opus-5-5`) and effort (`low` to `max`) |
| `EMBEDDING_PROVIDER` | `openai` or `local`. `local` downloads ~130 MB to `backend/.cache` on first start. Each provider has its own Qdrant collection, so re-upload PDFs after switching |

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
venv\Scripts\python scripts\smoke_test.py  # end to end against the running API (makes real model calls)
```

## How it works

1. Sign up / log in (JWT).
2. Upload a PDF (max 20MB). Ingestion runs in the background: extract → chunk (~500 tokens, 50 overlap) → embed → Qdrant, scoped to that user and document.
3. Chat streams tokens over SSE. The model must call `search_document` (vector search) before answering from the file.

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
| `DELETE` | `/documents/{id}` | File + vectors |
| `POST` | `/chat/{id}` | Non-streaming answer |
| `POST` | `/chat/{id}/stream` | SSE (`token`, `tool_call`, `provider`, `done`) |
| `GET` | `/chat/{id}/conversations` | Threads for a file |
| `GET` | `/chat/{id}/history/{conversation_id}` | Messages |
