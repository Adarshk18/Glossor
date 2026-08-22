# Glean

Upload a PDF and chat with it. Glean extracts the text, embeds chunks in Qdrant, and answers with a tool-calling RAG agent over OpenAI.

## Stack

- **Frontend** — Next.js 16 (App Router) + Tailwind
- **Backend** — FastAPI, SQLAlchemy, Alembic
- **Postgres** — users, documents, chunks, chat history
- **Qdrant** — vector search over document chunks
- **OpenAI** — embeddings (`text-embedding-3-small`) and chat (`gpt-4o-mini`)

## Prerequisites

- Docker Desktop (for Postgres + Qdrant)
- Python 3.12
- Node.js 20+
- An OpenAI API key

## Run locally

### 1. Databases

```bash
docker compose up -d
```

Postgres is published on **5650**, Qdrant on **6333**.

### 2. Backend

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # then edit OPENAI_API_KEY and SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
copy .env.example .env.local   # Windows; or cp on macOS/Linux
npm run dev
```

Open http://localhost:3000 — sign up, upload a PDF, and ask a question.

## How it works

1. Sign up / log in (JWT).
2. Upload a PDF (max 20MB). Ingestion runs in the background: extract → chunk → embed → Qdrant.
3. Chat streams tokens over SSE. The model calls `search_document` (vector search scoped to that file and user) before answering.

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
| `POST` | `/chat/{id}/stream` | SSE (`token`, `tool_call`, `done`) |
| `GET` | `/chat/{id}/conversations` | Threads for a file |
| `GET` | `/chat/{id}/history/{conversation_id}` | Messages |
