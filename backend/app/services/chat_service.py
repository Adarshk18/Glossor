import json
import logging
import uuid

from sqlalchemy.orm import Session

from app.models import ChatMessage, Document
from app.services.llm_service import ChatBackend
from app.services.tools_service import TOOLS, execute_tool_call

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 5

SYSTEM_PROMPT = (
    "You are a helpful assistant that answers questions about a "
    "specific document the user has uploaded. Use the search_document "
    "tool whenever a question requires information FROM the document's "
    "content. Use get_document_info for questions about the document "
    "itself (filename, upload date). If the document doesn't contain "
    "relevant information to answer a question, say so honestly rather "
    "than making something up. Keep answers clear and concise, and "
    "cite specific details from the retrieved passages when relevant."
)


def _load_conversation_history(conversation_id: uuid.UUID, db: Session) -> list[dict]:
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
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

    return formatted


def _build_messages(conversation_id: uuid.UUID, db: Session) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *_load_conversation_history(conversation_id, db),
    ]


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


def ask_document(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
) -> dict:
    if conversation_id is None:
        conversation_id = uuid.uuid4()

    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise ValueError("Document not found.")

    history = _build_messages(conversation_id, db)
    history.append({"role": "user", "content": question})
    _save_message(
        conversation_id, document_id, owner_id, "user", db, content=question
    )

    sources_used: list[str] = []
    backend = ChatBackend()

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            response = backend.create(
                messages=history,
                tools=TOOLS,
                stream=False,
            )
        except Exception:
            logger.exception("Chat completion failed on OpenAI and Groq")
            fallback = (
                "I couldn't reach the language model. Please try again in a moment."
            )
            _save_message(
                conversation_id,
                document_id,
                owner_id,
                "assistant",
                db,
                content=fallback,
            )
            return {
                "answer": fallback,
                "conversation_id": conversation_id,
                "sources": sources_used,
                "provider": backend.provider,
            }

        message = response.choices[0].message

        if message.tool_calls:
            assistant_tool_calls = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ]

            history.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": assistant_tool_calls,
                }
            )
            _save_message(
                conversation_id,
                document_id,
                owner_id,
                "assistant",
                db,
                content=message.content,
                tool_calls=assistant_tool_calls,
            )

            for tc in message.tool_calls:
                arguments = json.loads(tc.function.arguments or "{}")
                result = execute_tool_call(
                    tool_name=tc.function.name,
                    tool_arguments=arguments,
                    document_id=str(document_id),
                    owner_id=str(owner_id),
                    db=db,
                )
                if tc.function.name == "search_document":
                    sources_used.append(result)

                history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    }
                )
                _save_message(
                    conversation_id,
                    document_id,
                    owner_id,
                    "tool",
                    db,
                    content=result,
                    tool_call_id=tc.id,
                )
            continue

        final_answer = message.content or ""
        history.append({"role": "assistant", "content": final_answer})
        _save_message(
            conversation_id,
            document_id,
            owner_id,
            "assistant",
            db,
            content=final_answer,
        )
        return {
            "answer": final_answer,
            "conversation_id": conversation_id,
            "sources": sources_used,
            "provider": backend.provider,
        }

    return {
        "answer": (
            "I wasn't able to complete this request after several tool calls. "
            "Please try rephrasing your question."
        ),
        "conversation_id": conversation_id,
        "sources": sources_used,
        "provider": backend.provider,
    }


def ask_document_stream(
    question: str,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: Session,
):
    if conversation_id is None:
        conversation_id = uuid.uuid4()

    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise ValueError("Document not found.")

    history = _build_messages(conversation_id, db)
    history.append({"role": "user", "content": question})
    _save_message(
        conversation_id, document_id, owner_id, "user", db, content=question
    )

    yield {"type": "start", "conversation_id": str(conversation_id)}

    sources_used: list[str] = []
    backend = ChatBackend()
    announced_provider = False

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            stream = backend.create(
                messages=history,
                tools=TOOLS,
                stream=True,
            )
        except Exception:
            logger.exception("Streaming chat failed on OpenAI and Groq")
            yield {
                "type": "error",
                "message": (
                    "I couldn't reach the language model. Please try again in a moment."
                ),
            }
            return

        if not announced_provider:
            yield {"type": "provider", "name": backend.provider}
            announced_provider = True

        content_accumulator = ""
        tool_call_accumulators: dict[int, dict] = {}

        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta is None:
                continue

            if delta.content:
                content_accumulator += delta.content
                yield {"type": "token", "content": delta.content}

            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index if tc_delta.index is not None else 0
                    if idx not in tool_call_accumulators:
                        tool_call_accumulators[idx] = {
                            "id": "",
                            "name": "",
                            "arguments": "",
                        }
                    if tc_delta.id:
                        tool_call_accumulators[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            tool_call_accumulators[idx]["name"] += (
                                tc_delta.function.name
                            )
                        if tc_delta.function.arguments:
                            tool_call_accumulators[idx]["arguments"] += (
                                tc_delta.function.arguments
                            )

        if tool_call_accumulators:
            assistant_tool_calls = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": tc["arguments"],
                    },
                }
                for tc in tool_call_accumulators.values()
            ]

            history.append(
                {
                    "role": "assistant",
                    "content": content_accumulator or None,
                    "tool_calls": assistant_tool_calls,
                }
            )
            _save_message(
                conversation_id,
                document_id,
                owner_id,
                "assistant",
                db,
                content=content_accumulator or None,
                tool_calls=assistant_tool_calls,
            )

            for tc in tool_call_accumulators.values():
                yield {"type": "tool_call", "name": tc["name"]}

                try:
                    arguments = json.loads(tc["arguments"]) if tc["arguments"] else {}
                except json.JSONDecodeError:
                    arguments = {}

                result = execute_tool_call(
                    tool_name=tc["name"],
                    tool_arguments=arguments,
                    document_id=str(document_id),
                    owner_id=str(owner_id),
                    db=db,
                )
                if tc["name"] == "search_document":
                    sources_used.append(result)

                history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": result,
                    }
                )
                _save_message(
                    conversation_id,
                    document_id,
                    owner_id,
                    "tool",
                    db,
                    content=result,
                    tool_call_id=tc["id"],
                )
            continue

        history.append({"role": "assistant", "content": content_accumulator})
        _save_message(
            conversation_id,
            document_id,
            owner_id,
            "assistant",
            db,
            content=content_accumulator,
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
