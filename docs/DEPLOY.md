# Deploy Glossor for public use (free tier)

This is a three-piece deploy, plus an Anthropic API key. The hosting needs no credit card if you stay on the free plans, but **free web services sleep**, so the first request after idle can take 30–60 seconds. Claude usage is paid (see the end).

| Piece | Free host | What it runs |
| --- | --- | --- |
| Frontend | [Vercel](https://vercel.com) Hobby | Next.js UI |
| API | [Render](https://render.com) Free web service | FastAPI |
| Postgres | [Neon](https://neon.tech) Free | users, documents, chat |

Claude is the only AI service: uploaded PDFs are stored with Anthropic's Files API, and Claude reads the whole PDF to answer each question. There is no vector database and no embedding model to host.

---

## 1. Neon Postgres

1. Create a project at neon.tech.
2. Copy the connection string (use the pooled URL if they offer one, SSL on).
3. Example: `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`

You will paste this into Render as `DATABASE_URL`.

---

## 2. Render (API)

1. New **Web Service**, connect the GitHub repo.
2. Root directory: `backend`
3. Build: `pip install -r requirements.txt`
4. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Environment variables:

```
ENVIRONMENT=production
DATABASE_URL=postgresql://...neon...
SECRET_KEY=<long random string, 32+ chars>
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_CHAT_MODEL=claude-opus-5-5
ANTHROPIC_EFFORT=medium
ANTHROPIC_REFUSAL_FALLBACK=true
FRONTEND_ORIGINS=https://YOUR-APP.vercel.app
```

6. After the service is up, run migrations once. In Render **Shell**:

```
alembic upgrade head
```

Note the public URL, e.g. `https://glossor-api.onrender.com`.

**Uploads:** Render’s free disk is ephemeral, so the local copy of each PDF is lost on restart. Chat keeps working: Claude reads Anthropic's copy (by the file id stored in Postgres), not the local file.

---

## 3. Vercel (frontend)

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

## 4. Smoke test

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
| Claude | Every question sends the whole PDF as input tokens; prompt caching makes follow-ups within 5 minutes much cheaper (see the README for rough figures). Storing files with the Files API is free. |
| Render/Vercel/Neon | Free if you accept sleep + size limits |

Do **not** commit API keys. Set them only in the host dashboards.
