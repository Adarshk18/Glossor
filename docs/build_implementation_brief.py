"""Build docs/Glossor-Implementation-Brief.pdf: how Glossor is built, in 3 pages.

Every file:line reference and code excerpt is read from the code when the
PDF is built, so the brief can't drift from the code. Run from anywhere:

    backend\\venv\\Scripts\\python docs\\build_implementation_brief.py
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "Glossor-Implementation-Brief.pdf"

LLM = "backend/app/services/llm_service.py"
CHAT = "backend/app/services/chat_service.py"
DOCS = "backend/app/services/document_service.py"
PDF = "backend/app/services/pdf_service.py"
DOC_ROUTER = "backend/app/routers/documents.py"
CHAT_ROUTER = "backend/app/routers/chat.py"
MODEL = "backend/app/models/chat_message.py"
SECURITY = "backend/app/core/security.py"
UI = "frontend/components/workspace.tsx"
TESTS = "backend/tests/test_chat_history.py"
ERRORS = "backend/app/core/errors.py"
API_TS = "frontend/lib/api.ts"
SMOKE = "backend/scripts/smoke_test.py"

MONO = "Courier"
for _font in (
    Path(r"C:\Windows\Fonts\consola.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
):
    if _font.exists():
        pdfmetrics.registerFont(TTFont("BriefMono", str(_font)))
        MONO = "BriefMono"
        break

INK = colors.HexColor("#1c1814")
SOFT = colors.HexColor("#5c554c")
LINE = colors.HexColor("#e4d9c6")
PAPER = colors.HexColor("#f6f0e3")
ACCENT = colors.HexColor("#c45c26")


# ---------------------------------------------------------------------------
# Reading the code
# ---------------------------------------------------------------------------

_cache: dict[str, list[str]] = {}


def _lines(rel: str) -> list[str]:
    if rel not in _cache:
        _cache[rel] = (ROOT / rel).read_text(encoding="utf-8").splitlines()
    return _cache[rel]


def line_of(rel: str, needle: str, after: str | None = None) -> int:
    """1-based line of needle in rel; with after, the first one after that."""
    lines = _lines(rel)
    start = line_of(rel, after) if after else 0
    hits = [i + 1 for i, text in enumerate(lines) if needle in text and i + 1 > start]
    if not hits:
        raise SystemExit(f"{needle!r} not found in {rel}")
    if after is None and len(hits) > 1:
        raise SystemExit(f"{needle!r} is not unique in {rel}: lines {hits}")
    return hits[0]


def unit_test_count() -> int:
    return sum(
        len(re.findall(r"^(?:async )?def test_", path.read_text(encoding="utf-8"), re.M))
        for path in (ROOT / "backend/tests").glob("test_*.py")
    )


def smoke_check_count() -> int:
    return sum(1 for line in _lines(SMOKE) if re.match(r"\s+check\(", line))


def at(rel: str, needle: str, after: str | None = None) -> str:
    return f"{Path(rel).name}:{line_of(rel, needle, after)}"


def excerpt(rel: str, needle: str, count: int, after: str | None = None):
    first = line_of(rel, needle, after)
    body = "\n".join(_lines(rel)[first - 1 : first - 1 + count])
    return first, first + count - 1, textwrap.dedent(body)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

BODY = ParagraphStyle(
    "body", fontName="Helvetica", fontSize=8.7, leading=11.4, textColor=INK,
    spaceAfter=3,
)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.8, leading=10, textColor=SOFT)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.8, leading=9.8, spaceAfter=0)
CELL_HEAD = ParagraphStyle(
    "cell_head", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white
)
TITLE = ParagraphStyle(
    "title", fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=INK,
    spaceAfter=2,
)
KICKER = ParagraphStyle(
    "kicker", fontName="Helvetica", fontSize=9, leading=12, textColor=SOFT,
    spaceAfter=8,
)
H2 = ParagraphStyle(
    "h2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK,
    spaceBefore=6, spaceAfter=3,
)
CODE = ParagraphStyle(
    "code", fontName=MONO, fontSize=7.2, leading=8.9, textColor=INK,
)
CAPTION = ParagraphStyle(
    "caption", fontName=MONO, fontSize=7, leading=9, textColor=ACCENT, spaceAfter=1,
)


def c(text: str) -> str:
    """Inline code."""
    return f'<font name="{MONO}" size="8">{escape(text)}</font>'


def ref(rel: str, needle: str, after: str | None = None) -> str:
    return f'<font name="{MONO}" size="7.6" color="#c45c26">{at(rel, needle, after)}</font>'


def p(text: str, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(text, style)


def code_box(rel: str, parts: list[tuple[str, int]] | list[tuple[str, int, str]]):
    """One or more excerpts of a file, each from its anchor, in one box."""
    texts, ranges = [], []
    for part in parts:
        needle, count = part[0], part[1]
        after = part[2] if len(part) > 2 else None
        first, last, body = excerpt(rel, needle, count, after)
        texts.append(body)
        ranges.append(f"{first}-{last}" if last > first else str(first))
    caption = f"{rel}  ·  lines {', '.join(ranges)}"
    box = Table(
        [[Preformatted("\n   …\n".join(texts), CODE)]],
        colWidths=[7.0 * inch],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PAPER),
                ("LINEBEFORE", (0, 0), (0, -1), 2, ACCENT),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        ),
    )
    return [Paragraph(escape(caption), CAPTION), box, Spacer(1, 3)]


def feature(title: str, how: str, box: list, special: str) -> list:
    # A feature may break across pages, but never between a heading and its
    # first paragraph, or inside a code excerpt.
    return [
        KeepTogether([p(title, H2), p(how)]),
        KeepTogether(box),
        p(f'<font color="#c45c26"><b>What is special:</b></font> {special}'),
    ]


def table(rows: list[list[str]], widths: list[float]) -> Table:
    data = [[Paragraph(cell, CELL_HEAD) for cell in rows[0]]]
    data += [[Paragraph(cell, CELL) for cell in row] for row in rows[1:]]
    return Table(
        data,
        colWidths=[w * inch for w in widths],
        repeatRows=1,
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER]),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        ),
    )


def footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(SOFT)
    canvas.drawString(0.75 * inch, 0.45 * inch, "Glossor · implementation brief")
    canvas.drawRightString(7.75 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------


def story() -> list:
    s: list = []

    s.append(p("Glossor: how it is built", TITLE))
    s.append(
        p(
            "Upload a PDF, ask questions, get answers from Claude with the pages "
            "they came from. The main features, the line of code behind each "
            "one, and why it is built that way.",
            KICKER,
        )
    )

    s.append(
        table(
            [
                ["Browser", "API", "Database", "AI"],
                [
                    "Next.js 16, React 19, Tailwind. One chat screen: "
                    + c("workspace.tsx"),
                    "FastAPI + SQLAlchemy. Routers for auth, documents and chat; "
                    "the logic is in " + c("app/services"),
                    "Postgres: users, documents (with Claude's file id and page "
                    "count), chat messages (with tags and cited pages). Alembic "
                    "migrations.",
                    "Claude " + c("claude-opus-5-5") + " is the only AI service: "
                    "Files API for PDFs, Messages API (streaming) for answers.",
                ],
            ],
            [1.6, 1.75, 1.9, 1.75],
        )
    )
    s.append(Spacer(1, 6))

    s.append(p("Not the usual RAG pipeline", H2))
    s.append(
        p(
            "A classic RAG app cuts the PDF into chunks, embeds them, stores them "
            "in a vector database and sends Claude the few chunks closest to the "
            "question. That misses answers spread over pages, and it can't read "
            "scans, charts or tables. Glossor sends the <b>whole PDF</b> with "
            "every question (by its Files API id), so Claude reads every page's "
            "text <i>and</i> image. Two things make that practical: prompt caching "
            "(repeat reads of the PDF come from the cache) and Claude's own "
            "citations (each answer names the pages it used). PDFs are limited to "
            f"600 pages ({ref(PDF, 'MAX_PDF_PAGES = 600')}), the most Claude reads "
            "in one PDF."
        )
    )

    s.append(p("At a glance", H2))
    s.append(
        table(
            [
                ["Feature", "Where", "The idea"],
                [
                    "PDF goes to Claude once",
                    ref(DOCS, "file_id = llm_service.upload_pdf("),
                    "Background task checks the PDF, uploads it to the Files API, "
                    "keeps the file id.",
                ],
                [
                    "Whole PDF + citations + cache",
                    ref(LLM, "def document_block("),
                    "One document block per question: citations on, cache "
                    "breakpoint on the PDF.",
                ],
                [
                    "Streaming with page sources",
                    ref(LLM, "def stream_answer("),
                    "Plain text streams at once; cited blocks are held to the end "
                    "of the block, then shown.",
                ],
                [
                    "<b>Edit and resend</b> (new)",
                    ref(CHAT, "if edit_message_id is not None:"),
                    "Deletes the edited question and everything after it, in the "
                    "same commit as the new one.",
                ],
                [
                    "<b>Tag a question or answer</b> (new)",
                    ref(CHAT, "def tagged_question("),
                    "Quotes the tagged message ahead of the question, rebuilt the "
                    "same way every time.",
                ],
                [
                    "<b>New chat fix</b>",
                    ref(UI, "function resetView() {"),
                    "A view number drops replies that arrive for a chat the user "
                    "has left.",
                ],
                [
                    "<b>Retry, Stop, Copy</b> (new)",
                    ref(UI, "function retry(answer: UiMessage) {"),
                    "Retry is an edit-and-resend of the last question; Stop aborts "
                    "the stream.",
                ],
                [
                    "<b>Saved sources, delete thread</b> (new)",
                    ref(MODEL, "sources = Column("),
                    "Cited pages are stored with the answer, so they come back "
                    "with the history.",
                ],
                [
                    "Owner-scoped history",
                    ref(CHAT, "def _conversation_rows("),
                    "Every query filters by conversation, document and owner.",
                ],
            ],
            [1.85, 1.55, 3.6],
        )
    )

    # 1 -------------------------------------------------------------------
    s.extend(
        feature(
            "1. Uploading: the PDF goes to Claude once",
            "The upload endpoint stores the file (20 MB at most, "
            f"{ref(DOC_ROUTER, 'MAX_FILE_SIZE_BYTES = 20')}) and answers at once; "
            f"a background task ({ref(DOC_ROUTER, 'background_tasks.add_task(')}) "
            "does the rest with its own database session. pypdf turns away "
            f"password-protected PDFs ({ref(PDF, 'if reader.is_encrypted:')}) and "
            "PDFs over 600 pages, then the file is uploaded and its id saved.",
            code_box(DOCS, [("page_count = count_pdf_pages(document.file_path)", 10)]),
            "the Files API id is only ever read from the user's own document row, "
            "never taken from the browser. Deleting a document deletes Claude's "
            f"copy first ({ref(DOCS, 'llm_service.delete_file(document.anthropic_file_id)')}), "
            "and if that fails the document stays listed so the user can retry.",
        )
    )

    # 2 -------------------------------------------------------------------
    s.extend(
        feature(
            "2. Asking: the whole PDF, with citations and caching",
            "Each question is one Messages API request. "
            f"{c('build_messages')} ({ref(LLM, 'def build_messages(')}) puts the "
            "document block first in the first user message, then the "
            "conversation, then the new question.",
            code_box(LLM, [("def document_block(", 11)]),
            "two cache breakpoints. The one on the document block is shared by "
            "every conversation about that PDF; the top-level "
            f"{c('cache_control')} ({ref(LLM, 'cache_control', 'def _request(')}) "
            "caches the conversation up to the newest message. Because the prompt "
            "only ever grows at the end, each request re-reads the last one from "
            "the cache. Checked against the live API: a follow-up read 2,663 "
            "tokens from the cache, a new conversation on the same PDF 2,648. The "
            f"request also sets the effort level ({ref(LLM, 'kwargs[\"output_config\"]')}) "
            "and a server-side fallback that retries a declined question on "
            f"another Claude model ({ref(LLM, 'kwargs[\"fallbacks\"]')}).",
        )
    )

    # 3 -------------------------------------------------------------------
    s.extend(
        feature(
            "3. Streaming answers with the pages they cite",
            "The stream endpoint sends Server-Sent Events: " + c("start")
            + " (with the saved question's id), " + c("status") + ", "
            + c("token") + " … and " + c("done") + " (with the saved answer's "
            "id and its cited pages). " + c("stream_answer")
            + " works on the raw stream events.",
            code_box(
                LLM,
                [('elif event.type == "content_block_delta" and event.index in blocks:', 17)],
            ),
            "in the live stream a cited block's " + c("citations_delta")
            + " arrives before its text, so the code knows a block is cited before "
            "showing any of it. Uncited text streams straight away; a cited block "
            "(a short phrase or a page excerpt) is held until it ends and goes "
            f"through {c('render_block')} ({ref(LLM, 'def render_block(')}), which "
            "shows a pasted excerpt as a quote with its page instead of repeated "
            "text. " + c("end_page_number") + " is exclusive "
            f"({ref(LLM, 'end_page_number is exclusive')}). The answer saved to "
            f"the database is exactly what the user saw ({ref(LLM, 'answer.text = shown')}).",
        )
    )

    # 4 -------------------------------------------------------------------
    s.extend(
        feature(
            "4. Edit a question and send it again (new)",
            "Edit opens the question in place; <i>Save &amp; send</i> posts the new "
            "text with " + c("edit_message_id")
            + f" ({ref(UI, 'editMessageId: replaceFrom?.serverId')}). "
            f"{c('prepare_question')} ({ref(CHAT, 'def prepare_question(')}) runs "
            "before the stream starts, so a wrong id comes back as a plain 400.",
            code_box(CHAT, [("if edit_message_id is not None:", 11)]),
            "the edited question and every message after it are deleted by "
            "timestamp, and the deletions and the new question are committed "
            f"together ({ref(CHAT, 'db.commit()  # the edit')}): if anything fails "
            "the old conversation is still there. The screen makes the same cut "
            f"({ref(UI, 'const cut = replaceFrom')}). Claude never sees the "
            "replaced answers, so they can't steer the new one.",
        )
    )

    # 5 -------------------------------------------------------------------
    s.extend(
        feature(
            "5. Tag your earlier question or Claude's answer (new)",
            "Tag on any saved message puts it above the message box; the question "
            "is sent with " + c("reply_to_message_id") + ". The backend checks the "
            "tagged message is in the same conversation "
            f"({ref(CHAT, 'if reply_to_message_id is not None:')}) and saves the "
            "plain question with a " + c("reply_to_id") + " link.",
            code_box(
                CHAT,
                [
                    ("def tagged_question(", 9),
                    ("reply_to_id = getattr(row, \"reply_to_id\", None)", 3),
                ],
            ),
            "the quote is not stored. It is rebuilt from " + c("reply_to_id")
            + " by the same function on every request, so the turn Claude saw last "
            "time is repeated word for word and the prompt cache keeps working "
            f"(unit test at {ref(TESTS, 'def test_stored_tagged_questions_are_rebuilt_the_same_way')}). "
            "The system prompt tells Claude to answer about the tagged message "
            f"({ref(CHAT, 'A question can start with a <tagged_message>')}); long "
            "answers are quoted up to 4,000 characters. If the tagged message is "
            "deleted later, the foreign key sets the link to NULL. Live check: "
            "tagging the answer <i>“the total due is 535.00 USD”</i> and asking "
            "<i>“Write that amount out in words”</i> gave “five hundred thirty-five”.",
        )
    )

    # 6 -------------------------------------------------------------------
    s.extend(
        feature(
            "6. Fixing New chat",
            "<b>The bug:</b> New chat cleared the screen, but replies already on "
            "their way for the old chat (a history load, or the rest of a "
            "streaming answer) still arrived afterwards and filled the cleared "
            "chat again. On an empty chat the click also changed nothing visible.",
            code_box(
                UI,
                [
                    ("function resetView() {", 10),
                    ("const history = await api.getHistory(document.id, id);", 2),
                ],
            ),
            "every async step remembers the view number it started in and does "
            "nothing if the view has moved on; New chat also stops the stream. "
            "The bar now says <i>New chat</i> (or the first question), the "
            "message box gets the focus, and a tag or edit in progress is "
            "dropped. Checked in the browser: New chat clicked one second into "
            "an answer stays empty.",
        )
    )

    # 7 -------------------------------------------------------------------
    s.append(p("7. Smaller additions", H2))
    s.append(
        table(
            [
                ["Feature", "How it works"],
                [
                    "Retry",
                    "Re-sends the question above the last answer as an edit, so "
                    f"the old answer is replaced ({ref(UI, 'function retry(answer: UiMessage) {')}).",
                ],
                [
                    "Stop",
                    "Aborts the request (AbortController); the answer is marked "
                    "<i>Stopped</i> and is not saved. The unanswered question is "
                    "joined to the next one so the request stays valid "
                    f"({ref(LLM, 'if merged and merged[-1][0] == role:')}).",
                ],
                [
                    "Copy, Esc, auto-grow",
                    "Copy any message; Esc removes a tag; the message box grows "
                    "with the text.",
                ],
                [
                    "History",
                    "Reopens a thread with its cited pages (new " + c("sources")
                    + " column, migration " + c("b35179773d78")
                    + "); the × deletes a thread "
                    f"({ref(CHAT_ROUTER, 'def delete_conversation_endpoint(')}).",
                ],
            ],
            [1.3, 5.7],
        )
    )

    # 8 -------------------------------------------------------------------
    s.append(p("8. Errors, security and tests", H2))
    s.append(
        p(
            "Every error the user can see is a plain sentence. The API answers bad "
            "input with what to fix (" + ref(ERRORS, "def validation_message(")
            + "), gives bare HTTP errors a sentence, and logs anything unexpected "
            "while answering with a plain 500. That catch-all sits inside the "
            "CORS layer (" + ref(ERRORS, "class CatchUnexpectedErrors:")
            + "), so the browser can read it instead of seeing a network failure. "
            "The browser turns network drops into plain words and never shows a "
            "raw JavaScript error (" + ref(API_TS, "export function friendlyMessage(")
            + ")."
        )
    )
    s.append(
        p(
            "Bearer JWTs; passwords hashed with bcrypt "
            f"({ref(SECURITY, 'pwd_context = CryptContext(')}). Every conversation "
            "query filters by conversation, document <i>and</i> owner "
            f"({ref(CHAT, 'def _conversation_rows(')}), so a conversation id sent "
            "by a browser can never pull another user's messages into Claude's "
            "context. "
            f"{unit_test_count()} unit tests (" + c("pytest")
            + f") and a {smoke_check_count()}-check end-to-end test ("
            + c("scripts/smoke_test.py")
            + ") that makes real Claude calls."
        )
    )
    return s


def main() -> None:
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.65 * inch,
        title="Glossor: how it is built",
        author="Glossor",
    )
    doc.build(story(), onFirstPage=footer, onLaterPages=footer)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
