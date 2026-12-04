import logging
import uuid
from dataclasses import dataclass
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
    "shown to the user separately, with their page numbers. "
    "A question can start with a <tagged_message>: one of the user's earlier "
    "questions or one of your earlier answers, which the user tagged. Answer "
    "that question about the tagged message specifically, still using the "
    "document. The chat window shows plain text, so do not use "
    "Markdown (no ** for bold, no # headings, no tables); use short "
    "paragraphs, and lines starting with '- ' for lists."
)

READING_STATUS = "Reading the document…"

# A tagged message is quoted ahead of the question; very long answers are
# cut here (the full message is still earlier in the conversation).
TAG_QUOTE_LIMIT = 4000


class ChatRequestError(ValueError):
    """A question that can't be asked as sent; the message is for the user."""


class DocumentNotReady(ChatRequestError):
    """The document has no Anthropic copy to read yet."""


@dataclass
class PreparedQuestion:
    conversation_id: uuid.UUID
    document_id: uuid.UUID
    owner_id: uuid.UUID
    user_message_id: uuid.UUID
    messages: list[dict]


def tagged_question(target: Any, question: str) -> str:
    """The question as Claude sees it, with the tagged message quoted first."""
    if target is None or not target.content:
        return question
    author = "assistant" if target.role == "assistant" else "user"
    quoted = target.content.strip()
    if len(quoted) > TAG_QUOTE_LIMIT:
        quoted = quoted[:TAG_QUOTE_LIMIT].rstrip() + " …"
    return f'<tagged_message from="{author}">\n{quoted}\n</tagged_message>\n\n{question}'


def _turns_from_rows(rows: Iterable[Any]) -> list[tuple[str, str]]:
    """The questions and answers of a stored conversation, oldest first.

    Tagged questions are rebuilt the same way every time, so each request
    repeats the previous one word for word and the prompt cache keeps
    working. Conversations from before Claude read the whole PDF also hold
    tool calls and tool results; only their questions and answers are kept.
    """
    rows = list(rows)
    by_id = {row.id: row for row in rows}
    turns: list[tuple[str, str]] = []
    for row in rows:
        if row.role not in ("user", "assistant") or not row.content:
            continue
        if row.tool_calls:
            continue
        text = row.content
        reply_to_id = getattr(row, "reply_to_id", None)
        if row.role == "user" and reply_to_id is not None:
            text = tagged_question(by_id.get(reply_to_id), row.content)
        turns.append((row.role, text))
    return turns


def _conversation_rows(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    db: Session,
) -> list[ChatMessage]:
    # Scoped to the owner and document: a conversation_id sent by a client
    # must never pull another user's messages into the model's context.
    return (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == owner_id,
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )


def _document_context(document: Document) -> str:
    uploaded = document.created_at.strftime("%d %B %Y")
    pages = f"{document.page_count} pages" if document.page_count else "page count unknown"
    return f"File name: {document.filename}. Uploaded on {uploaded}. {pages}."


def prepare_question(
    question: str,
    document: Document,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
    edit_message_id: uuid.UUID | None = None,
    reply_to_message_id: uuid.UUID | None = None,
) -> PreparedQuestion:
    """Check the request, apply an edit, save the question, build the prompt.

    Runs before any answer streams, so a bad request is a plain HTTP error.
    Editing a question deletes it and everything after it in the
    conversation; the new question takes its place.
    """
    if document.status != "completed" or not document.anthropic_file_id:
        raise DocumentNotReady("This document is still being read. Please wait a moment and try again.")
    if (edit_message_id or reply_to_message_id) and conversation_id is None:
        raise ChatRequestError(
            "That message isn't in this chat any more. Please reopen the chat and try again."
        )

    rows: list[ChatMessage] = []
    if conversation_id is not None:
        rows = _conversation_rows(conversation_id, document.id, owner_id, db)
    else:
        conversation_id = uuid.uuid4()

    if edit_message_id is not None:
        edited = next(
            (r for r in rows if r.id == edit_message_id and r.role == "user"), None
        )
        if edited is None:
            raise ChatRequestError(
                "That question is no longer in this chat. It may have been edited or deleted."
            )
        replaced = [r.id for r in rows if r.created_at >= edited.created_at]
        rows = [r for r in rows if r.created_at < edited.created_at]
        db.query(ChatMessage).filter(ChatMessage.id.in_(replaced)).delete(
            synchronize_session=False
        )

    reply_target = None
    if reply_to_message_id is not None:
        reply_target = next(
            (r for r in rows if r.id == reply_to_message_id and r.content), None
        )
        if reply_target is None:
            raise ChatRequestError(
                "The message you tagged is no longer in this chat. Remove the tag and ask again."
            )

    turns = _turns_from_rows(rows)
    turns.append(("user", tagged_question(reply_target, question)))
    messages = llm_service.build_messages(
        llm_service.document_block(
            document.anthropic_file_id, document.filename, _document_context(document)
        ),
        turns,
    )

    user_message_id = uuid.uuid4()
    db.add(
        ChatMessage(
            id=user_message_id,
            conversation_id=conversation_id,
            document_id=document.id,
            owner_id=owner_id,
            role="user",
            content=question,
            reply_to_id=reply_target.id if reply_target is not None else None,
        )
    )
    db.commit()  # the edit's deletions and the new question, together

    return PreparedQuestion(
        conversation_id=conversation_id,
        document_id=document.id,
        owner_id=owner_id,
        user_message_id=user_message_id,
        messages=messages,
    )


def _save_answer(
    prepared: PreparedQuestion, answer: llm_service.Answer, db: Session
) -> uuid.UUID | None:
    """Save the answer and return its id, or None if it wasn't saved.

    An empty answer isn't saved, and neither are error notes: those would be
    sent to Claude with every later question. A failed save is logged and the
    answer is still shown; it just can't be tagged or retried later.
    """
    if not answer.text:
        return None
    message_id = uuid.uuid4()
    try:
        db.add(
            ChatMessage(
                id=message_id,
                conversation_id=prepared.conversation_id,
                document_id=prepared.document_id,
                owner_id=prepared.owner_id,
                role="assistant",
                content=answer.text,
                sources=answer.sources or None,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Saving the answer in conversation %s failed", prepared.conversation_id)
        return None
    return message_id


def ask_document(prepared: PreparedQuestion, db: Session) -> dict:
    result = {
        "conversation_id": prepared.conversation_id,
        "user_message_id": prepared.user_message_id,
        "assistant_message_id": None,
        "sources": [],
    }
    try:
        answer = llm_service.complete_answer(SYSTEM_PROMPT, prepared.messages)
    except Exception as exc:
        logger.exception("Claude request failed")
        return {**result, "answer": llm_service.user_message_for(exc)}

    return {
        **result,
        "answer": answer.text,
        "sources": answer.sources,
        "assistant_message_id": _save_answer(prepared, answer, db),
    }


def ask_document_stream(prepared: PreparedQuestion, db: Session) -> Iterator[dict]:
    yield {
        "type": "start",
        "conversation_id": str(prepared.conversation_id),
        "user_message_id": str(prepared.user_message_id),
    }
    yield {"type": "status", "message": READING_STATUS}

    answer: llm_service.Answer | None = None
    try:
        for kind, value in llm_service.stream_answer(SYSTEM_PROMPT, prepared.messages):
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

    assistant_message_id = _save_answer(prepared, answer, db)
    yield {
        "type": "done",
        "conversation_id": str(prepared.conversation_id),
        "assistant_message_id": str(assistant_message_id) if assistant_message_id else None,
        "sources": answer.sources,
    }


def delete_conversation(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    db: Session,
) -> int:
    deleted = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == owner_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return deleted
