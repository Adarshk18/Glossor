import json
import uuid

from sqlalchemy.orm import Session
from app.config import settings
from app.models import ChatMessage, Document
from app.services.tools_service import TOOLS, execute_tool_call
from app.services.embedding_service import client as openai_client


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
        entry: dict = {"role": m.role}
        if m.content is not None:
            entry["content"] = m.content
        if m.tool_calls is not None:
            entry["tool_calls"] = m.tool_calls
        if m.tool_call_id is not None:
            entry["tool_call_id"] = m.tool_call_id
        formatted.append(entry)

    return formatted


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

    history = _load_conversation_history(conversation_id, db)

    if not history:
        history.append({"role": "system", "content": SYSTEM_PROMPT})

    history.append({"role": "user", "content": question})
    _save_message(conversation_id, document_id,
                  owner_id, "user", db, content=question)

    sources_used: list[str] = []

    # the agent loop
    for _ in range(MAX_TOOL_ITERATIONS):
        response = openai_client.chat.completions.create(
            model=settings.OPENAI_CHAT_MODEL,
            messages=history,
            tools=TOOLS,
        )

        choice = response.choices[0]
        message = choice.message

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

            history.append({
                "role": "assistant",
                "content": message.content,
                "tool_calls": assistant_tool_calls,
            })

            _save_message(
                conversation_id, document_id, owner_id, "assistant", db, content=message.content, tool_calls=assistant_tool_calls,
            )

            for tc in message.tool_calls:
                arguments = json.loads(tc.function.arguments)

                result = execute_tool_call(
                    tool_name=tc.function.name,
                    tool_arguments=arguments,
                    document_id=str(document_id),
                    owner_id=str(owner_id),
                    db=db,
                )

                if tc.function.name == "search_document":
                    sources_used.append(result)

                history.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

                _save_message(
                    conversation_id, document_id, owner_id, "tool", db,
                    content=result,
                    tool_call_id=tc.id,
                )

            continue
        else:
            final_answer = message.content or ""
            history.append({"role": "assistant", "content": final_answer})
            _save_message(
                conversation_id, document_id, owner_id, "assistant", db, content=final_answer,
            )

            return {
                "answer": final_answer,
                "conversation_id": conversation_id,
                "sources": sources_used,
            }

    return {
        "answer": "I wasn't able to complete this requestt after several tool calls. Please try refreshing your question.",
        "conversation_id":  conversation_id,
        "sources": sources_used,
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

    history = _load_conversation_history(conversation_id, db)
    if not history:
        history.append({"role": "system", "content": SYSTEM_PROMPT})

    history.append({"role": "user", "content": question})
    _save_message(conversation_id, document_id,
                  owner_id, "user", db, content=question)

    sources_used: list[str] = []

    for _ in range(MAX_TOOL_ITERATIONS):
        stream = openai_client.chat.completions.create(
            model=settings.OPENAI_CHAT_MODEL,
            messages=history,
            tools=TOOLS,
            stream=True,
        )

        content_accumulator = ""
        tool_call_accumulators: dict[int, dict] = {}

        for chunk in stream:
            delta = chunk.choices[0].delta

            if delta.content:
                content_accumulator += delta.content
                yield {"type": "token", "content": delta.content}

            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    if idx not in tool_call_accumulators:
                        tool_call_accumulators[idx] = {
                            "id": "", "name": "", "arguments": ""
                        }
                    if tc_delta.id:
                        tool_call_accumulators[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            tool_call_accumulators[idx]["name"] += tc_delta.function.name
                        if tc_delta.function.arguments:
                            tool_call_accumulators[idx]["arguments"] += tc_delta.function.arguments

        if tool_call_accumulators:
            # A full round of tool calls has now been assembled from
            # deltas - record the assistant's request, then execute
            # each tool and feed results back.
            assistant_tool_calls = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                }
                for tc in tool_call_accumulators.values()
            ]

            history.append({
                "role": "assistant",
                "content": content_accumulator or None,
                "tool_calls": assistant_tool_calls,
            })
            _save_message(
                conversation_id, document_id, owner_id, "assistant", db,
                content=content_accumulator or None,
                tool_calls=assistant_tool_calls,
            )

            for tc in tool_call_accumulators.values():
                yield {"type": "tool_call", "name": tc["name"]}

                arguments = json.loads(
                    tc["arguments"]) if tc["arguments"] else {}
                result = execute_tool_call(
                    tool_name=tc["name"], tool_arguments=arguments,
                    document_id=str(document_id), owner_id=str(owner_id), db=db,
                )
                if tc["name"] == "search_document":
                    sources_used.append(result)

                history.append(
                    {"role": "tool", "tool_call_id": tc["id"], "content": result})
                _save_message(
                    conversation_id, document_id, owner_id, "tool", db,
                    content=result, tool_call_id=tc["id"],
                )

            continue
        else:
            # No tool calls this round - content_accumulator holds the
            # complete final answer, already streamed token-by-token
            # to the caller above.
            history.append(
                {"role": "assistant", "content": content_accumulator})
            _save_message(
                conversation_id, document_id, owner_id, "assistant", db,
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
