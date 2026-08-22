"""Build docs/Glossor-Interview-Guide.pdf — interview bible for Glossor."""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).resolve().parent / "Glossor-Interview-Guide.pdf"

_MONO = "Courier"
for _path in (
    Path(r"C:\Windows\Fonts\consola.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
):
    if _path.exists():
        pdfmetrics.registerFont(TTFont("GuideMono", str(_path)))
        _MONO = "GuideMono"
        break

INK = colors.HexColor("#1c1814")
SOFT = colors.HexColor("#5c554c")
LINE = colors.HexColor("#e4d9c6")
PAPER = colors.HexColor("#fbf7ee")
ACCENT = colors.HexColor("#c45c26")
HEAD_BG = colors.HexColor("#161310")


def styles():
    base = getSampleStyleSheet()
    s = {
        "cover_kicker": ParagraphStyle(
            "cover_kicker",
            parent=base["Normal"],
            fontName="Times-Italic",
            fontSize=11,
            textColor=ACCENT,
            spaceAfter=8,
        ),
        "cover_title": ParagraphStyle(
            "cover_title",
            parent=base["Title"],
            fontName="Times-Bold",
            fontSize=32,
            leading=36,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=13,
            leading=18,
            textColor=SOFT,
            spaceAfter=18,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Times-Bold",
            fontSize=16,
            leading=20,
            textColor=INK,
            spaceBefore=16,
            spaceAfter=8,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Times-Bold",
            fontSize=12.5,
            leading=16,
            textColor=INK,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=10.5,
            leading=15,
            textColor=INK,
            alignment=TA_JUSTIFY,
            spaceAfter=8,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=10.5,
            leading=14.5,
            textColor=INK,
            leftIndent=12,
            spaceAfter=3,
        ),
        "q": ParagraphStyle(
            "q",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=10.5,
            leading=14.5,
            textColor=ACCENT,
            spaceBefore=8,
            spaceAfter=3,
        ),
        "code": ParagraphStyle(
            "code",
            fontName=_MONO,
            fontSize=8,
            leading=10.5,
            textColor=INK,
            alignment=TA_LEFT,
            leftIndent=0,
            spaceBefore=0,
            spaceAfter=0,
        ),
        "caption": ParagraphStyle(
            "caption",
            parent=base["Normal"],
            fontName="Times-Italic",
            fontSize=9,
            leading=12,
            textColor=SOFT,
            spaceAfter=10,
        ),
        "cell": ParagraphStyle(
            "cell",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=8.5,
            leading=11.5,
            textColor=INK,
        ),
        "cell_h": ParagraphStyle(
            "cell_h",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=8.5,
            leading=11.5,
            textColor=colors.white,
        ),
        "footer": ParagraphStyle(
            "footer",
            parent=base["Normal"],
            fontName="Times-Italic",
            fontSize=8,
            textColor=SOFT,
        ),
    }
    return s


S = styles()


def P(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return ListFlowable(
        [ListItem(P(i, "bullet"), leftIndent=8, bulletColor=ACCENT) for i in items],
        bulletType="bullet",
        start="•",
        leftIndent=16,
        bulletFontName="Times-Bold",
        bulletFontSize=10,
        spaceAfter=8,
    )


def code(text):
    block = Preformatted(text.strip("\n"), S["code"])
    box = Table([[block]], colWidths=[6.5 * inch])
    box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PAPER),
                ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return box


def table(headers, rows, widths):
    head = [P(h, "cell_h") for h in headers]
    body = [[P(c, "cell") for c in row] for row in rows]
    grid = Table([head] + body, colWidths=widths, repeatRows=1)
    grid.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
                ("BACKGROUND", (0, 1), (-1, -1), PAPER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PAPER, colors.white]),
            ]
        )
    )
    return grid


def header_footer(canvas, doc):
    canvas.saveState()
    w, h = letter
    canvas.setFillColor(HEAD_BG)
    canvas.rect(0, h - 36, w, 36, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Times-Bold", 10)
    canvas.drawString(0.85 * inch, h - 23, "GLOSSOR")
    canvas.setFont("Times-Italic", 9)
    canvas.drawRightString(w - 0.85 * inch, h - 23, "Interview guide  ·  document agent")
    canvas.setFillColor(ACCENT)
    canvas.rect(0, h - 38, w, 3, fill=1, stroke=0)
    canvas.setFillColor(LINE)
    canvas.rect(0.75 * inch, 0.55 * inch, w - 1.5 * inch, 0.4, fill=1, stroke=0)
    canvas.setFillColor(SOFT)
    canvas.setFont("Times-Italic", 8)
    canvas.drawString(0.85 * inch, 0.38 * inch, "Private interview notes  ·  do not paste API keys here")
    canvas.drawRightString(w - 0.85 * inch, 0.38 * inch, f"{doc.page}")
    canvas.restoreState()


def cover_header(canvas, doc):
    header_footer(canvas, doc)


def build():
    story = []

    story += [
        Spacer(1, 24),
        P("Product + systems interview bible", "cover_kicker"),
        P("Glossor", "cover_title"),
        P(
            "A document agent: upload a PDF, retrieve the right passages, "
            "and answer with a tool-calling RAG loop. This packet is what you "
            "say when an interviewer asks how you built it, what each piece "
            "does, and how ingestion and retrieval work under the hood.",
            "cover_sub",
        ),
        P(
            "<b>How to use this.</b> Skim sections 1–4 the night before. "
            "Memorize the two pipelines (ingestion + retrieval) and the 60-second "
            "demo script. The Q&amp;A in section 8 is written in spoken language, "
            "not blog posts."
        ),
        P(
            "<b>Name.</b> A <i>gloss</i> is a note written in the margin of a "
            "manuscript to explain the text. A <i>glossor</i> is the agent that "
            "writes those glosses. I checked product search, GitHub, and app "
            "stores: there is no shipping document-chat product named Glossor. "
            "(glossor.com is a parked domain for sale; Swedish “glossor” means "
            "vocabulary flashcards — unrelated.)"
        ),
        P(
            "<b>Why not Glean.</b> Glean is an existing enterprise workplace-search "
            "company. Reusing that name in an interview is a liability."
        ),
        P("1. What it is (say this out loud)", "h1"),
        P(
            "<b>One sentence.</b> Glossor is a multi-tenant web app where a user "
            "signs up, uploads a PDF, and chats with an agent that can only "
            "answer from that file — it searches the document with embeddings "
            "before it speaks."
        ),
        P(
            "<b>What it is not.</b> It is not ChatGPT with a file attached. It is "
            "not a general web agent. It does not search the internet. It does "
            "not read other users’ documents. It is RAG + tool calling, scoped "
            "to one owner and one document, with history persisted in Postgres."
        ),
        P("<b>60-second pitch</b>", "h2"),
        P(
            "“I built a document agent. You upload a PDF. The backend extracts "
            "text with pypdf, splits it into overlapping token windows with "
            "tiktoken, embeds each window with OpenAI text-embedding-3-small, "
            "and upserts the vectors into Qdrant with a payload of document_id "
            "and owner_id. At question time the LLM does not get the whole PDF. "
            "It has two tools: search_document and get_document_info. "
            "search_document embeds the query, filters Qdrant to that user and "
            "file, returns the top-5 passages, and only then does the model "
            "write the answer. Tokens stream over SSE. If OpenAI chat is down, "
            "the same tool loop runs on Groq. Embeddings still need OpenAI.”"
        ),
        P("2. Architecture", "h1"),
        P(
            "Two processes plus two data stores. The Next.js app is a client of "
            "the FastAPI app. FastAPI never talks to the browser except over HTTP "
            "and SSE. Postgres is the source of truth for users, documents, "
            "chunk text, and chat messages. Qdrant is a derived index of "
            "embeddings. If Qdrant is wiped you can rebuild it from the chunks "
            "table; if Postgres is wiped the product is gone."
        ),
        code(
            """
Browser (Next.js, localhost:3000 / Vercel)
    |  JSON + Bearer JWT + SSE
FastAPI (uvicorn, :8000 / Render)
    |-- Postgres  users, documents, chunks, chat_messages
    |-- Qdrant    vectors + payload {document_id, owner_id, chunk_index, content}
    |-- OpenAI    embeddings always; chat primary (gpt-4o-mini)
    \\-- Groq      chat fallback (llama-3.3-70b-versatile)
            """
        ),
        P(
            "Background work: PDF ingest runs in a FastAPI BackgroundTask with "
            "its <b>own</b> SQLAlchemy session. The request session is closed "
            "when the 201 is sent; passing that session into the task is a "
            "classic bug (I hit it, then fixed it)."
        ),
        P("3. Stack — where, why, how", "h1"),
    ]

    story.append(
        table(
            ["Layer", "Choice", "Where it is used", "Why this, not X"],
            [
                [
                    "UI",
                    "Next.js 16 App Router, React 19, Tailwind 4",
                    "frontend/ — login, signup, library, streaming chat",
                    "App Router + client components for localStorage JWT and SSE. Not Pages Router. No extra UI kit.",
                ],
                [
                    "API",
                    "FastAPI + Uvicorn + Pydantic v2",
                    "backend/app — routers, schemas, lifespan",
                    "Sync SQLAlchemy is simpler than async for this size. Pydantic validates request bodies.",
                ],
                [
                    "Auth",
                    "JWT (python-jose) + bcrypt (passlib)",
                    "routers/auth.py, core/security.py, deps.py",
                    "Stateless Bearer tokens for an SPA. HTTPBearer auto_error=False so missing tokens are 401 not 403.",
                ],
                [
                    "Relational DB",
                    "Postgres 16 + SQLAlchemy 2 + Alembic",
                    "users, documents, chunks, chat_messages",
                    "Need ACID, FKs, cascade deletes. SQLite would fight concurrent ingest + chat.",
                ],
                [
                    "PDF parse",
                    "pypdf",
                    "pdf_service.extract_text_from_pdf",
                    "Digital PDFs only. No OCR. Encrypted files fail honestly.",
                ],
                [
                    "Chunking",
                    "tiktoken cl100k_base, 500 / 50 overlap",
                    "chunking_service.chunk_text",
                    "Token windows match the embedding tokenizer family. Overlap keeps a sentence from being split across a retrieval miss.",
                ],
                [
                    "Embeddings",
                    "OpenAI text-embedding-3-small, 1536-d",
                    "embedding_service; Qdrant VectorParams(size=1536)",
                    "Cheap, good enough. Groq has no matching embedding API, so ingest cannot fail over to Groq.",
                ],
                [
                    "Vector DB",
                    "Qdrant, cosine distance",
                    "qdrant_service — upsert, search, delete",
                    "Filter by payload. Cosine matches OpenAI unit-ish embeddings. Not FAISS (no filter/ACL). Not pgvector (wanted a dedicated ANN store).",
                ],
                [
                    "Chat LLM",
                    "gpt-4o-mini, fallback Groq llama-3.3-70b-versatile",
                    "llm_service.ChatBackend, chat_service",
                    "Tool calling on both. Sticky fallback: if OpenAI fails once in a request, later tool-loop turns skip it.",
                ],
                [
                    "Streaming",
                    "OpenAI stream=True → SSE",
                    "POST /chat/{id}/stream, text/event-stream",
                    "EventSource cannot set Authorization; the UI uses fetch + ReadableStream.",
                ],
                [
                    "Local infra",
                    "Docker Compose: Postgres :5650, Qdrant :6333",
                    "docker-compose.yml",
                    "Host ports avoid clashing with a local Postgres on 5432.",
                ],
            ],
            [1.05 * inch, 1.7 * inch, 1.85 * inch, 2.15 * inch],
        )
    )

    story += [
        Spacer(1, 8),
        P("Code map (say the file names)", "h2"),
    ]
    story.append(
        table(
            ["File", "Job"],
            [
                ["backend/app/main.py", "FastAPI app, CORS, lifespan → ensure Qdrant collection"],
                ["backend/app/config.py", "Pydantic Settings from backend/.env"],
                ["backend/app/core/security.py", "hash / verify password, JWT encode/decode"],
                ["backend/app/core/deps.py", "get_current_user from Bearer token"],
                ["backend/app/routers/auth.py", "signup, login, /me"],
                ["backend/app/routers/documents.py", "upload, list, get, delete + background ingest"],
                ["backend/app/routers/chat.py", "chat, stream, history, conversations"],
                ["backend/app/services/pdf_service.py", "page text extraction"],
                ["backend/app/services/chunking_service.py", "token windows"],
                ["backend/app/services/embedding_service.py", "OpenAI embeddings, batched 64"],
                ["backend/app/services/qdrant_service.py", "collection, upsert, search, delete"],
                ["backend/app/services/document_service.py", "ingest orchestration, own Session"],
                ["backend/app/services/tools_service.py", "tool JSON schemas + executors"],
                ["backend/app/services/llm_service.py", "OpenAI then Groq"],
                ["backend/app/services/chat_service.py", "agent loop + SSE events"],
                ["frontend/lib/api.ts", "REST + SSE parser"],
                ["frontend/components/workspace.tsx", "library + chat UI"],
            ],
            [2.6 * inch, 4.15 * inch],
        )
    )

    story += [
        PageBreak(),
        P("4. Ingestion pipeline (they will ask this)", "h1"),
        P(
            "Trigger: <font face='Courier'>POST /documents/upload</font> with a "
            "multipart PDF, max 20MB. Auth required. File is written under "
            "<font face='Courier'>backend/uploads/{uuid}.pdf</font>. A Document "
            "row is inserted with status=<font face='Courier'>pending</font>. "
            "The handler returns 201 immediately and schedules "
            "<font face='Courier'>process_document(document_id)</font>."
        ),
        P("<b>Step 1 — Extract</b>", "h2"),
        P(
            "pypdf.PdfReader walks each page, extract_text(), prefixes "
            "<font face='Courier'>[Page N]</font>. Password PDFs raise "
            "PDFExtractionError. Image-only scans produce no text → we fail "
            "the document instead of embedding empty strings. There is no OCR "
            "(Tesseract / vision LLM). If they ask “what about scans?”, say "
            "that is a known gap: add OCR or a multimodal parser next."
        ),
        P("<b>Step 2 — Chunk</b>", "h2"),
        P(
            "Encode the whole text with tiktoken <font face='Courier'>cl100k_base</font> "
            "(same family as GPT-4 / embedding-3). Slide a window of "
            "<b>500 tokens</b> with <b>50-token overlap</b>. Decode each window "
            "back to a string. Tiny files that already fit in 500 tokens become "
            "one chunk."
        ),
        P(
            "Why tokens not characters? Embedding models bill and truncate in "
            "tokens. A 500-character chunk of English is not the same as 500 "
            "tokens of a table-heavy invoice."
        ),
        P(
            "Why overlap? If a sentence straddles a cut, both chunks contain "
            "it. Retrieval can still hit the fact. 10% overlap is a common "
            "starting point; 50/500 is that."
        ),
        P("<b>Spoken demo of chunking</b> (draw this on a whiteboard)", "h2"),
        code(
            """
Raw text (simplified):
  "Invoice from PortLume. Total due 399. Paid 3 March 2026. ..."

tiktoken.encode(text) -> [1196, 8834, 422, ... ]   # token ids

window 0: tokens [0:500]     -> chunk_0 string
window 1: tokens [450:950]   -> chunk_1 string   # 50-token overlap
window 2: tokens [900:1400]  -> chunk_2 string
...
last window: remaining tokens, then stop

Each chunk is stored twice:
  Postgres chunks(content, chunk_index, vector_id, token_count)
  Qdrant    point id=vector_id, vector=embedding, payload=content+ids
            """
        ),
        P("<b>Step 3 — Embed</b>", "h2"),
        P(
            "OpenAI embeddings.create, model text-embedding-3-small. Input is "
            "a list of chunk strings, batched 64 at a time so a long PDF does "
            "not blow the request size. Output: 1536 floats per chunk. Qdrant "
            "collection is created with size=1536, distance=COSINE. If you "
            "change the embedding model you must recreate the collection — "
            "dimensions must match."
        ),
        P(
            "What is an embedding? A point in 1536-dimensional space where "
            "<i>nearby</i> means <i>semantically similar</i>, not string-equal. "
            "“invoice total” and “amount due” land close even if they share "
            "few characters."
        ),
        P("<b>Spoken demo of embedding + store</b>", "h2"),
        code(
            """
embed_texts_batch(["Invoice from PortLume...", "Total due 399..."])
  -> [
       [0.01, -0.22, ... 1536 numbers],   # chunk 0
       [0.04, -0.19, ... 1536 numbers],   # chunk 1
     ]

Qdrant upsert PointStruct(
  id:        "a3f1-...",          # UUID, also stored as chunks.vector_id
  vector:    [0.01, -0.22, ...],
  payload: {
    document_id: "<doc uuid>",
    owner_id:    "<user uuid>",
    chunk_index: 0,
    content:     "Invoice from PortLume..."
  }
)
            """
        ),
        P(
            "Payload is not the vector. The vector is for ANN search. The "
            "payload is what we return to the LLM and how we filter. "
            "document_id + owner_id in the filter is the ACL: user A cannot "
            "retrieve user B’s chunks even if they guess a document UUID."
        ),
        P("<b>Step 4 — Status</b>", "h2"),
        P(
            "On success: document.status = completed. On extract error or any "
            "exception: rollback uncommitted chunk rows, delete any Qdrant "
            "points for that document, status = failed, error_message set. "
            "The UI polls GET /documents/{id} every 2s while pending/processing."
        ),
        P(
            "Delete path: remove the file, delete Qdrant points with the same "
            "filter, delete the Document row (chunks cascade)."
        ),
        P("5. Retrieval + agent loop (they will ask this too)", "h1"),
        P(
            "The model does <b>not</b> receive the PDF. The system prompt tells "
            "it to call search_document whenever the answer needs file content, "
            "and get_document_info for filename / upload time."
        ),
        P("<b>Naive RAG vs this design</b>", "h2"),
        P(
            "Naive RAG: embed the question, fetch top-k, stuff them into the "
            "prompt, generate. Always retrieves, even for “what’s the filename?”"
        ),
        P(
            "Glossor: the LLM is an agent with tools. It decides whether to "
            "search, how to phrase the query (not always the user’s words), "
            "and can search more than once. Max 5 tool iterations so a loop "
            "cannot run forever."
        ),
        P("<b>search_document, under the hood</b>", "h2"),
        code(
            """
query = "invoice amount and date"          # model-written, not raw user text
qvec  = embed_text(query)                  # same model as ingest, 1536-d

Qdrant.search(
  query_vector = qvec,
  query_filter = must(
      document_id == this file,
      owner_id    == this user,
  ),
  limit = 5,
  # cosine similarity: 1 = identical direction, 0 = orthogonal
)

return joined passages:
  [Relevance score: 0.81]
  [Page 1] Invoice ... Total due 399 ...
            """
        ),
        P(
            "Those strings go back as a tool message. The next LLM call sees: "
            "system, history, user question, assistant tool_call, tool result. "
            "Then it writes the final answer (or calls the tool again)."
        ),
        P("<b>Why cosine?</b> OpenAI embeddings are used with cosine in the "
          "docs. Cosine ignores vector length and compares angle — good when "
          "you care about topic, not magnitude. Euclidean would also work if "
          "vectors are normalized; we stay with cosine to match the collection "
          "config."),
        P("<b>Why top-5?</b> Enough context for an invoice-sized PDF, small "
          "enough for gpt-4o-mini’s context and cost. If they ask about long "
          "books: raise top-k, add reranking (cross-encoder), or hierarchical "
          "summaries. We do not rerank today."),
        P("<b>History.</b> Every role the API needs (user, assistant with "
          "tool_calls, tool, final assistant) is stored in chat_messages. "
          "On the next turn we prepend the system prompt again (it is not "
          "persisted) and replay the thread. The UI only shows user + assistant "
          "text."),
        P("<b>Streaming.</b> stream=True on the chat API. We assemble tool-call "
          "deltas by index because arguments arrive in pieces. SSE events: "
          "start, provider (openai|groq), token, tool_call, done, error. "
          "The browser cannot use EventSource (no custom headers), so it "
          "parses <font face='Courier'>data: {...}\\n\\n</font> from fetch."),
        P("6. Auth, tenancy, safety", "h1"),
        bullets(
            [
                "Signup hashes the password with bcrypt, lowercases email, returns a JWT (sub = user id).",
                "Login verifies hash; wrong password raises 401 (early bug: it returned the exception object and could 500).",
                "Every document and chat query is owner_id == current_user.id.",
                "Qdrant filter repeats owner_id so a bug in SQL still cannot leak vectors.",
                "JWT in localStorage is XSS-sensitive; fine for a portfolio app, not a bank. HttpOnly cookies would be the upgrade.",
                "CORS allowlist from FRONTEND_ORIGINS. Production must list the Vercel origin or the browser blocks chat.",
            ]
        ),
        P("7. Groq fallback", "h1"),
        P(
            "Chat only. llm_service.ChatBackend tries OpenAI first. On any "
            "exception it sets a sticky flag and uses Groq’s OpenAI-compatible "
            "endpoint (<font face='Courier'>https://api.groq.com/openai/v1</font>) "
            "with llama-3.3-70b-versatile, which supports tool calling. Later "
            "iterations in the same question do not wait on OpenAI again."
        ),
        P(
            "Embeddings cannot fail over: ingest still needs OpenAI. If they "
            "ask “why not Groq embeddings?” — Groq does not expose the same "
            "1536-d model. Mixing embedding spaces would make cosine search "
            "meaningless."
        ),
        PageBreak(),
        P("8. RAG interview Q&amp;A (spoken answers)", "h1"),
        P("What is RAG?", "q"),
        P(
            "Retrieval-augmented generation. Instead of relying on the model’s "
            "training weights for facts in my PDF, I retrieve relevant snippets "
            "at question time and put them in the prompt. That grounds the "
            "answer and lets me cite sources."
        ),
        P("Why not stuff the whole PDF into the prompt?", "q"),
        P(
            "Context limits, cost, and noise. A 20MB PDF can be tens of "
            "thousands of tokens. Extra tokens dilute attention. Retrieval "
            "gives the model five dense passages instead of the whole book."
        ),
        P("Why chunk at all?", "q"),
        P(
            "Embedding models have an input cap, and a single vector for a "
            "whole document averages away local facts. I want a vector per "
            "passage so “amount due” hits the invoice table, not the letterhead."
        ),
        P("How do you choose chunk size?", "q"),
        P(
            "Tradeoff. Smaller chunks retrieve more precisely but may miss "
            "surrounding context. Larger chunks keep context but blur the "
            "vector. 500 tokens with 50 overlap is a standard starting point "
            "for 1536-d OpenAI embeddings. I would tune with retrieval eval "
            "(hit rate on a labeled question set) if this were production."
        ),
        P("What is overlap for?", "q"),
        P(
            "Boundary facts. If “Total due 399” sits on the cut, both neighbors "
            "contain it. Without overlap that sentence can vanish from both "
            "windows or lose its subject."
        ),
        P("How do you embed, exactly?", "q"),
        P(
            "I send the chunk string to OpenAI embeddings.create. I get a list "
            "of 1536 floats. I store that as the Qdrant vector and keep the "
            "raw string in the payload and in Postgres. At query time I embed "
            "the search query with the same model — never mix models."
        ),
        P("Why the same model at query time?", "q"),
        P(
            "Embedding spaces are not interchangeable. A query vector from "
            "model B is not comparable to document vectors from model A. "
            "Cosine would be garbage."
        ),
        P("How do you store vectors?", "q"),
        P(
            "Qdrant point: UUID id, 1536-d vector, payload with document_id, "
            "owner_id, chunk_index, content. Collection uses cosine. I also "
            "store the text in Postgres so I can rebuild the index and show "
            "token_count."
        ),
        P("How do you retrieve?", "q"),
        P(
            "Embed the tool query. Qdrant kNN with a must-filter on document_id "
            "and owner_id. Top 5. Return content plus score to the model as a "
            "tool result. The model writes the user-facing answer."
        ),
        P("ANN vs exact kNN?", "q"),
        P(
            "Qdrant uses HNSW (approximate). At my scale — thousands of points, "
            "not billions — it is effectively exact. I would mention HNSW if "
            "they ask how it stays fast at millions of vectors: graph of "
            "proximity, log n search, recall vs latency tradeoff via ef."
        ),
        P("How do you stop the model hallucinating?", "q"),
        P(
            "I don’t fully stop it. I reduce it: system prompt says admit when "
            "the file has no answer; tools force a search; UI shows source "
            "passages. I do not do citation verification or groundedness "
            "scoring. That’s a follow-up."
        ),
        P("Agent vs naive RAG — why tools?", "q"),
        P(
            "The model can rewrite the query (“how much was I charged” → "
            "“invoice amount and date”), skip retrieval for metadata questions, "
            "and search twice if the first passages are weak. Naive RAG always "
            "does one retrieve with the raw question."
        ),
        P("What is a tool call, mechanically?", "q"),
        P(
            "The API returns an assistant message with tool_calls: name plus "
            "JSON arguments, no final text. I execute Python, append a role=tool "
            "message with tool_call_id, and call the model again. I persist both "
            "so the next user turn can continue the thread."
        ),
        P("Metadata filtering?", "q"),
        P(
            "That’s the Qdrant must-filter. In industry this is also how you "
            "implement folder, date, or ACL filters. I filter on tenant and "
            "document. I do not yet filter on page number even though I prefix "
            "[Page N] in the text."
        ),
        P("Hybrid search? Reranking?", "q"),
        P(
            "Not implemented. Hybrid would combine BM25 (keywords, invoice "
            "numbers) with dense vectors. Reranking would take top 20 from "
            "Qdrant and score with a cross-encoder. I would add those if "
            "keyword queries like “INV-1042” miss."
        ),
        P("How would you evaluate RAG?", "q"),
        P(
            "Build a set of questions with gold passages. Measure retrieval "
            "recall@k and MRR. For answers: faithfulness (does the sentence "
            "appear in sources) and answer relevance. I have not automated "
            "that yet; I tested on a real invoice PDF end-to-end."
        ),
        P("Failure modes?", "q"),
        P(
            "Scanned PDFs. Tables that extract as broken lines. Embedding API "
            "outage (ingest fails). Chat API outage (Groq covers chat, not "
            "embed). Closed SQLAlchemy session in background tasks (fixed). "
            "Lost system prompt on turn 2 (fixed). JWT in localStorage (XSS)."
        ),
        P("What would you build next?", "q"),
        P(
            "OCR. Multi-document chat. Hybrid search. Durable object storage "
            "for PDFs. HttpOnly cookies. Citation highlighting back to page. "
            "A retrieval eval set. Streaming the provider badge is already in "
            "the UI for Groq."
        ),
        P("9. Five-minute live demo script", "h1"),
        bullets(
            [
                "Open the app. “This is Glossor. Named after manuscript glosses.”",
                "Sign up (or log in). “JWT in localStorage, FastAPI HTTPBearer.”",
                "Upload a PDF. Watch status Queued → Processing → Ready. “That’s extract, chunk 500/50, embed 1536-d, Qdrant upsert, all in a background task with its own DB session.”",
                "Ask: “What is this file and what is the total?” Point at Searching the document… “That’s the tool call. The model is not guessing yet.”",
                "Open Sources. “These are the Qdrant hits with cosine scores. The answer is grounded in them.”",
                "Ask a follow-up. “History is replayed from Postgres; system prompt is prepended every turn.”",
                "If they ask about outages: “Chat falls back to Groq. You’ll see via groq. Uploads still need OpenAI embeddings.”",
            ]
        ),
        P("10. Deploying publicly for $0 infra", "h1"),
        P(
            "Full steps are in docs/DEPLOY.md. Short version you can say:"
        ),
        bullets(
            [
                "Frontend: Vercel Hobby, root frontend/, env NEXT_PUBLIC_API_URL.",
                "API: Render free web service, root backend/, uvicorn on $PORT.",
                "Postgres: Neon free, DATABASE_URL with sslmode=require, then alembic upgrade head on Render.",
                "Vectors: Qdrant Cloud free 1GB cluster + API key.",
                "CORS: FRONTEND_ORIGINS must be the Vercel https origin.",
                "Render sleeps; first request after idle is slow. Uploaded files on Render disk vanish on restart; vectors in Qdrant remain.",
                "OpenAI is the only required paid API. Groq free tier covers chat fallback.",
            ]
        ),
        P("11. Numbers to remember", "h1"),
    ]

    story.append(
        table(
            ["Knob", "Value", "If they ask why"],
            [
                ["Chunk size", "500 tokens", "Fits local facts; under embedding limits"],
                ["Overlap", "50 tokens", "~10%, protects cut sentences"],
                ["Tokenizer", "cl100k_base", "Matches GPT-4 / embedding-3 family"],
                ["Embedding", "text-embedding-3-small", "1536-d, cheap, cosine"],
                ["Top-k", "5", "Enough for invoices; cheap context"],
                ["Tool loop cap", "5", "Hard stop on runaway calls"],
                ["JWT TTL", "60 minutes", "ACCESS_TOKEN_EXPIRE_MINUTES"],
                ["PDF cap", "20 MB", "Memory; we read the whole file"],
                ["Embed batch", "64", "Stay under request size"],
                ["Chat primary", "gpt-4o-mini", "Tool calling, cost"],
                ["Chat fallback", "llama-3.3-70b-versatile", "Groq, tools supported"],
            ],
            [1.5 * inch, 2.1 * inch, 3.15 * inch],
        )
    )

    story += [
        Spacer(1, 10),
        P("12. Honest limitations (says seniority)", "h1"),
        bullets(
            [
                "Text PDFs only — no OCR, no DOCX, no images.",
                "One document per conversation, not a corpus search across files.",
                "No hybrid BM25, no reranker, no eval harness.",
                "Groq does not cover embeddings, so ingest is still OpenAI-dependent.",
                "Free deploys sleep; not an SLA.",
                "Passwords and JWTs are portfolio-grade, not SOC2.",
            ]
        ),
        P(
            "If they push on “production-ready”: I would add OCR, object storage, "
            "cookie sessions, hybrid search, tracing (LangSmith or OpenTelemetry), "
            "and a retrieval eval before calling it a product."
        ),
        Spacer(1, 16),
        P(
            "End of guide. Rehearse the two pipelines until you can draw them "
            "from memory: extract → chunk → embed → upsert, and "
            "question → tool → embed query → filter search → generate.",
            "caption",
        ),
    ]

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.75 * inch,
        title="Glossor interview guide",
        author="Glossor",
    )
    doc.build(story, onFirstPage=cover_header, onLaterPages=header_footer)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    build()
