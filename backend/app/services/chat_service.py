import logging
import uuid
from typing import Any, Iterable, Iterator

from sqlalchemy.orm import Session

from app.models import ChatMessage, Document
from app.services import llm_service

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You answer questions about the PDF document the user uploaded, which is "
    "attached at the start of the conversation together with its file name, "
    "upload date and page count. Answer from the document. If it doesn't "
    "contain the answer, say so plainly instead of guessing. Keep answers "
    "clear and concise, written in your own sentences: do not paste passages "
    "from the document into the answer, because the passages you cite are "
    "shown to the user separately, with their page numbers. The chat window "
    "shows plain text, so do not use "
    "Markdown (no ** for bold, no # headings, no tables); use short "
    "paragraphs, and lines starting with '- ' for lists."
)

READING_STATUS = "Reading the document…"


class DocumentNotReady(ValueError):
    """The document has no Anthropic copy to read yet."""


def _turns_from_rows(rows: Iterable[Any]) -> list[tuple[str, str]]:
    """The questions and answers of a stored conversation, oldest first.

    Conversations from before Claude read the whole PDF also hold tool calls
    and tool results; only their questions and final answers are kept.
    """
    turns: list[tuple[str, str]] = []
    for row in rows:
        if row.role not in ("user", "assistant") or not row.content:
            continue
        if row.tool_calls:
            continue
        turns.append((row.role, row.content))
    return turns


def _load_conversation(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    db: Session,
) -> list[tuple[str, str]]:
    # Scoped to the owner and document: a conversation_id sent by a client
    # must never pull another user's messages into the model's context.
    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == owner_id,
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return _turns_from_rows(rows)


def _save_message(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    role: str,
    content: str,
    db: Session,
) -> None:
    db.add(
        ChatMessage(
            conversation_id=conversation_id,
            document_id=document_id,
            owner_id=owner_id,
            role=role,
            content=content,
        )
    )
    db.commit()


def _document_context(document: Document) -> str:
    uploaded = document.created_at.strftime("%d %B %Y")
    pages = f"{document.page_count} pages" if document.page_count else "page count unknown"
    return f"File name: {document.filename}. Uploaded on {uploaded}. {pages}."


def _start_question(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> tuple[uuid.UUID, list[dict]]:
    if conversation_id is None:
        conversation_id = uuid.uuid4()

    document = (
        db.query(Document)
        .filter(Document.id == document_id, Document.owner_id == owner_id)
        .first()
    )
    if document is None:
        raise ValueError("Document not found.")
    if document.status != "completed" or not document.anthropic_file_id:
        raise DocumentNotReady("Document is not ready for chat.")

    turns = _load_conversation(conversation_id, document_id, owner_id, db)
    turns.append(("user", question))
    messages = llm_service.build_messages(
        llm_service.document_block(
            document.anthropic_file_id, document.filename, _document_context(document)
        ),
        turns,
    )

    _save_message(conversation_id, document_id, owner_id, "user", question, db)
    return conversation_id, messages


def ask_document(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> dict:
    conversation_id, messages = _start_question(
        question, document_id, owner_id, conversation_id, db
    )

    try:
        answer = llm_service.complete_answer(SYSTEM_PROMPT, messages)
    except Exception as exc:
        # Not saved: an error note in the history would be sent to Claude
        # with every later question.
        logger.exception("Claude request failed")
        return {
            "answer": llm_service.user_message_for(exc),
            "conversation_id": conversation_id,
            "sources": [],
        }

    if answer.text:
        _save_message(conversation_id, document_id, owner_id, "assistant", answer.text, db)
    return {
        "answer": answer.text,
        "conversation_id": conversation_id,
        "sources": answer.sources,
    }


def ask_document_stream(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> Iterator[dict]:
    conversation_id, messages = _start_question(
        question, document_id, owner_id, conversation_id, db
    )

    yield {"type": "start", "conversation_id": str(conversation_id)}
    yield {"type": "status", "message": READING_STATUS}

    answer: llm_service.Answer | None = None
    try:
        for kind, value in llm_service.stream_answer(SYSTEM_PROMPT, messages):
            if kind == "token":
                yield {"type": "token", "content": value}
            elif kind == "answer":
                answer = value
    except Exception as exc:
        logger.exception("Streaming Claude request failed")
        yield {"type": "error", "message": llm_service.user_message_for(exc)}
        return

    if answer is None:
        yield {"type": "error", "message": llm_service.MODEL_UNAVAILABLE_MESSAGE}
        return

    if answer.text:
        _save_message(conversation_id, document_id, owner_id, "assistant", answer.text, db)
    yield {
        "type": "done",
        "conversation_id": str(conversation_id),
        "sources": answer.sources,
    }
