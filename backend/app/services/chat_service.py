import json
import logging
import uuid
from typing import Iterator

from sqlalchemy.orm import Session

from app.models import ChatMessage, Document
from app.services.llm_service import AssistantTurn, ChatBackend
from app.services.tools_service import TOOLS, execute_tool_call

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 5

MODEL_UNAVAILABLE_MESSAGE = (
    "I couldn't reach the language model. Please try again in a moment."
)
MAX_ITERATIONS_MESSAGE = (
    "I wasn't able to complete this request after several tool calls. "
    "Please try rephrasing your question."
)
TOOL_FAILED_RESULT = (
    "The tool failed, so no result is available. Tell the user the document "
    "search is temporarily unavailable."
)

SYSTEM_PROMPT = (
    "You are a helpful assistant that answers questions about a "
    "specific document the user has uploaded. Use the search_document "
    "tool whenever a question requires information FROM the document's "
    "content. Use get_document_info for questions about the document "
    "itself (filename, upload date). If the document doesn't contain "
    "relevant information to answer a question, say so honestly rather "
    "than making something up. Keep answers clear and concise, and "
    "cite specific details from the retrieved passages when relevant. "
    "The chat window shows plain text, so do not use Markdown (no ** for "
    "bold, no # headings, no tables); use short paragraphs, and lines "
    "starting with '- ' for lists."
)


def _drop_incomplete_tool_exchanges(entries: list[dict]) -> list[dict]:
    """Remove tool calls whose results were never saved, and stray results.

    A stream the client abandons mid-tool-call leaves an assistant tool call
    without its results. Every provider rejects that history, which would
    break the conversation for good.
    """
    cleaned: list[dict] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        if entry["role"] == "assistant" and entry.get("tool_calls"):
            call_ids = [tc.get("id") for tc in entry["tool_calls"]]
            j = i + 1
            results: list[dict] = []
            while j < len(entries) and entries[j]["role"] == "tool":
                results.append(entries[j])
                j += 1
            answered = {r.get("tool_call_id") for r in results}
            if all(call_id in answered for call_id in call_ids):
                cleaned.append(entry)
                cleaned.extend(r for r in results if r.get("tool_call_id") in call_ids)
            i = j
            continue
        if entry["role"] == "tool":
            i += 1
            continue
        cleaned.append(entry)
        i += 1
    return cleaned


def _load_conversation_history(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    db: Session,
) -> list[dict]:
    # Scoped to the owner and document: a conversation_id sent by a client
    # must never pull another user's messages into the model's context.
    messages = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == owner_id,
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )

    formatted = []
    for m in messages:
        if m.role == "system":
            continue
        entry: dict = {"role": m.role}
        if m.content is not None:
            entry["content"] = m.content
        if m.tool_calls is not None:
            entry["tool_calls"] = m.tool_calls
        if m.tool_call_id is not None:
            entry["tool_call_id"] = m.tool_call_id
        formatted.append(entry)

    return _drop_incomplete_tool_exchanges(formatted)


def _save_message(
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    role: str,
    db: Session,
    content: str | None = None,
    tool_calls: list | None = None,
    tool_call_id: str | None = None,
) -> None:
    msg = ChatMessage(
        conversation_id=conversation_id,
        document_id=document_id,
        owner_id=owner_id,
        role=role,
        content=content,
        tool_calls=tool_calls,
        tool_call_id=tool_call_id,
    )
    db.add(msg)
    db.commit()


def _start_question(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> tuple[uuid.UUID, list[dict]]:
    if conversation_id is None:
        conversation_id = uuid.uuid4()

    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise ValueError("Document not found.")

    history = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *_load_conversation_history(conversation_id, document_id, owner_id, db),
        {"role": "user", "content": question},
    ]
    _save_message(conversation_id, document_id, owner_id, "user", db, content=question)
    return conversation_id, history


def _run_tool_turn(
    turn: AssistantTurn,
    history: list[dict],
    conversation_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    db: Session,
    sources_used: list[str],
) -> Iterator[str]:
    """Record the tool calls, run each tool and record its result.

    Yields each tool's name just before it runs.
    """
    tool_calls = turn.openai_tool_calls()
    history.append(
        {"role": "assistant", "content": turn.content or None, "tool_calls": tool_calls}
    )
    _save_message(
        conversation_id,
        document_id,
        owner_id,
        "assistant",
        db,
        content=turn.content or None,
        tool_calls=tool_calls,
    )

    for tc in turn.tool_calls:
        yield tc.name

        try:
            arguments = json.loads(tc.arguments) if tc.arguments else {}
        except json.JSONDecodeError:
            arguments = {}
        if not isinstance(arguments, dict):
            arguments = {}

        try:
            result = execute_tool_call(
                tool_name=tc.name,
                tool_arguments=arguments,
                document_id=str(document_id),
                owner_id=str(owner_id),
                db=db,
            )
        except Exception:
            logger.exception("Tool %s failed", tc.name)
            db.rollback()
            result = TOOL_FAILED_RESULT
        else:
            if tc.name == "search_document":
                sources_used.append(result)

        history.append({"role": "tool", "tool_call_id": tc.id, "content": result})
        _save_message(
            conversation_id,
            document_id,
            owner_id,
            "tool",
            db,
            content=result,
            tool_call_id=tc.id,
        )


def ask_document(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> dict:
    conversation_id, history = _start_question(
        question, document_id, owner_id, conversation_id, db
    )

    sources_used: list[str] = []
    backend = ChatBackend()

    def result(answer: str) -> dict:
        return {
            "answer": answer,
            "conversation_id": conversation_id,
            "sources": sources_used,
            "provider": backend.provider,
        }

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            turn = backend.complete(messages=history, tools=TOOLS)
        except Exception:
            logger.exception("Chat completion failed on every provider")
            _save_message(
                conversation_id,
                document_id,
                owner_id,
                "assistant",
                db,
                content=MODEL_UNAVAILABLE_MESSAGE,
            )
            return result(MODEL_UNAVAILABLE_MESSAGE)

        if turn.tool_calls:
            for _name in _run_tool_turn(
                turn, history, conversation_id, document_id, owner_id, db, sources_used
            ):
                pass
            continue

        history.append({"role": "assistant", "content": turn.content})
        _save_message(
            conversation_id, document_id, owner_id, "assistant", db, content=turn.content
        )
        return result(turn.content)

    return result(MAX_ITERATIONS_MESSAGE)


def ask_document_stream(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
):
    conversation_id, history = _start_question(
        question, document_id, owner_id, conversation_id, db
    )

    yield {"type": "start", "conversation_id": str(conversation_id)}

    sources_used: list[str] = []
    backend = ChatBackend()
    announced_provider: str | None = None

    for _ in range(MAX_TOOL_ITERATIONS):
        turn: AssistantTurn | None = None
        try:
            for kind, value in backend.stream(messages=history, tools=TOOLS):
                if kind == "provider":
                    if value != announced_provider:
                        announced_provider = value
                        yield {"type": "provider", "name": value}
                elif kind == "token":
                    yield {"type": "token", "content": value}
                elif kind == "turn":
                    turn = value
        except Exception:
            logger.exception("Streaming chat failed on every provider")
            yield {"type": "error", "message": MODEL_UNAVAILABLE_MESSAGE}
            return

        if turn is None:
            yield {"type": "error", "message": MODEL_UNAVAILABLE_MESSAGE}
            return

        if turn.tool_calls:
            for name in _run_tool_turn(
                turn, history, conversation_id, document_id, owner_id, db, sources_used
            ):
                yield {"type": "tool_call", "name": name}
            continue

        history.append({"role": "assistant", "content": turn.content})
        _save_message(
            conversation_id, document_id, owner_id, "assistant", db, content=turn.content
        )
        yield {
            "type": "done",
            "conversation_id": str(conversation_id),
            "sources": sources_used,
        }
        return

    yield {
        "type": "done",
        "conversation_id": str(conversation_id),
        "sources": sources_used,
        "error": "Max tool iterations reached.",
    }
