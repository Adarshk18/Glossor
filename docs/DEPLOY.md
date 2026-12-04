# Deploy Glossor for public use (free tier)

This is a four-piece deploy. Nothing here requires a credit card if you stay on the free plans, but **free web services sleep**, so the first request after idle can take 30–60 seconds.

| Piece | Free host | What it runs |
| --- | --- | --- |
| Frontend | [Vercel](https://vercel.com) Hobby | Next.js UI |
| API | [Render](https://render.com) Free web service | FastAPI |
| Postgres | [Neon](https://neon.tech) Free | users, documents, chunks, chat |
| Vectors | [Qdrant Cloud](https://cloud.qdrant.io) Free 1 GB | embeddings |

Chat can run on Anthropic (Claude), OpenAI or Groq, tried in `CHAT_PROVIDERS` order; if one fails, the next one answers. Embeddings come from OpenAI (paid) or a local CPU model (`EMBEDDING_PROVIDER=local`, free). The local model needs roughly 300 MB of RAM on top of the API, which is tight on Render's 512 MB free instance; use OpenAI embeddings there if the service runs out of memory.

---

## 1. Neon Postgres

1. Create a project at neon.tech.
2. Copy the connection string (use the pooled URL if they offer one, SSL on).
3. Example: `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`

You will paste this into Render as `DATABASE_URL`.

---

## 2. Qdrant Cloud

1. Sign up at cloud.qdrant.io, create a free cluster.
2. Copy the cluster URL (e.g. `https://xxxxx.cloud.qdrant.io`) and the API key.

---

## 3. Render (API)

1. New **Web Service**, connect the GitHub repo.
2. Root directory: `backend`
3. Build: `pip install -r requirements.txt`
4. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Environment variables:

```
ENVIRONMENT=production
DATABASE_URL=postgresql://...neon...
SECRET_KEY=<long random string, 32+ chars>
CHAT_PROVIDERS=anthropic,groq,openai
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_CHAT_MODEL=claude-opus-5-5
ANTHROPIC_EFFORT=medium
OPENAI_API_KEY=sk-...
OPENAI_CHAT_MODEL=gpt-4o-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
GROQ_API_KEY=gsk-...
GROQ_CHAT_MODEL=openai/gpt-oss-120b
EMBEDDING_PROVIDER=openai
QDRANT_URL=https://xxxxx.cloud.qdrant.io
QDRANT_API_KEY=...
QDRANT_COLLECTION_NAME=document_chunks
FRONTEND_ORIGINS=https://YOUR-APP.vercel.app
```

6. After the service is up, run migrations once. In Render **Shell**:

```
alembic upgrade head
```

Note the public URL, e.g. `https://glossor-api.onrender.com`.

**Uploads:** Render’s free disk is ephemeral. Uploaded PDFs are deleted on restart. Chat still works because Qdrant + Postgres keep chunks. If you need durable files later, put PDFs on Cloudflare R2 (free) and store the URL in `file_path`.

---

## 4. Vercel (frontend)

1. Import the GitHub repo in Vercel.
2. Root directory: `frontend`
3. Framework: Next.js (auto)
4. Environment variable:

```
NEXT_PUBLIC_API_URL=https://glossor-api.onrender.com
```

5. Deploy. Copy the Vercel URL.
6. Put that URL into Render’s `FRONTEND_ORIGINS` (comma-separated if you also keep localhost) and **redeploy the API**. CORS will reject the browser otherwise.

---

## 5. Smoke test

1. Open the Vercel URL.
2. Sign up.
3. Upload a small text PDF.
4. Wait until status is **Ready**.
5. Ask: “What is this document about?”

If the first API call hangs ~50s, Render was asleep. Reload once.

---

## Alternatives (still free)

- **Frontend:** Cloudflare Pages (also fine for Next.js static/export; Vercel is simpler for App Router).
- **API:** [Koyeb](https://www.koyeb.com) free instance, or [Fly.io](https://fly.io) small allowance.
- **Postgres:** Supabase free instead of Neon.
- **All-in-one:** Hugging Face Spaces with a Docker space — tight on RAM for this stack; not recommended.

---

## What you must pay for (or stay tiny)

| Cost | Why |
| --- | --- |
| Anthropic / OpenAI chat | Whichever is first in `CHAT_PROVIDERS` |
| OpenAI embeddings | Only with `EMBEDDING_PROVIDER=openai`; `local` is free |
| Groq | Free tier is usually enough for fallback chat |
| Render/Vercel/Neon/Qdrant | Free if you accept sleep + size limits |

Do **not** commit API keys. Set them only in the host dashboards.
