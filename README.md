# Glossor

A **document agent**. Upload a PDF, Glossor reads it, and you ask questions grounded in the file.

A *gloss* is a note written in the margin of a manuscript to explain the text. A **glossor** is the agent that writes those glosses.

## Stack

- **Frontend** — Next.js 16 (App Router) + Tailwind
- **Backend** — FastAPI, SQLAlchemy, Alembic
- **Postgres** — users, documents, chunks, chat history
- **Qdrant** — vector search over document chunk embeddings
- **OpenAI** — embeddings (`text-embedding-3-small`) and primary chat (`gpt-4o-mini`)
- **Groq** — chat fallback (`llama-3.3-70b-versatile`) if OpenAI fails

## Prerequisites

- Docker Desktop (Postgres + Qdrant)
- Python 3.12
- Node.js 20+
- An OpenAI API key (required for embeddings + primary chat)
- Optional: a Groq API key (chat fallback)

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
copy .env.example .env   # then set OPENAI_API_KEY, SECRET_KEY, optional GROQ_API_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000 — sign up, upload a PDF, ask a question.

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
