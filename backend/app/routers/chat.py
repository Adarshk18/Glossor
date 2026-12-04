import json as json_module
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models import ChatMessage, Document, User
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationHistoryResponse,
    ConversationListResponse,
    ConversationSummary,
)
from app.services.chat_service import (
    ChatRequestError,
    PreparedQuestion,
    ask_document,
    ask_document_stream,
    delete_conversation,
    prepare_question,
)

router = APIRouter(prefix="/chat", tags=["chat"])


def _get_owned_document(
    document_id: uuid.UUID, current_user: User, db: Session
) -> Document:
    document = (
        db.query(Document)
        .filter(Document.id == document_id, Document.owner_id == current_user.id)
        .first()
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that document. It may have been deleted.",
        )
    return document


def _require_ready(document: Document) -> None:
    if document.status != "completed" or not document.anthropic_file_id:
        detail = (
            document.error_message
            if document.status == "failed" and document.error_message
            else "This document is still being read. Please wait a moment and try again."
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _prepare(
    document_id: uuid.UUID, chat_request: ChatRequest, current_user: User, db: Session
) -> PreparedQuestion:
    document = _get_owned_document(document_id, current_user, db)
    _require_ready(document)
    try:
        return prepare_question(
            question=chat_request.question,
            document=document,
            owner_id=current_user.id,
            conversation_id=chat_request.conversation_id,
            db=db,
            edit_message_id=chat_request.edit_message_id,
            reply_to_message_id=chat_request.reply_to_message_id,
        )
    except ChatRequestError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{document_id}", response_model=ChatResponse)
def chat_with_document(
    document_id: uuid.UUID,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prepared = _prepare(document_id, chat_request, current_user, db)
    return ChatResponse(**ask_document(prepared, db))


@router.get(
    "/{document_id}/conversations",
    response_model=ConversationListResponse,
)
def list_conversations(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_document(document_id, current_user, db)

    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == current_user.id,
            ChatMessage.role == "user",
            ChatMessage.content.isnot(None),
        )
        .order_by(ChatMessage.created_at.desc())
        .all()
    )

    conversations: list[ConversationSummary] = []
    seen: set[uuid.UUID] = set()
    for message in rows:
        if message.conversation_id in seen:
            continue
        seen.add(message.conversation_id)
        preview = (message.content or "").strip().replace("\n", " ")
        conversations.append(
            ConversationSummary(
                conversation_id=message.conversation_id,
                last_message_at=message.created_at,
                preview=preview[:140] or None,
            )
        )

    return ConversationListResponse(conversations=conversations)


@router.get(
    "/{document_id}/history/{conversation_id}",
    response_model=ConversationHistoryResponse,
)
def get_conversation_history(
    document_id: uuid.UUID,
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_document(document_id, current_user, db)

    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.document_id == document_id,
            ChatMessage.owner_id == current_user.id,
            ChatMessage.role.in_(["user", "assistant"]),
            ChatMessage.content.isnot(None),
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    # Tool-call steps from before Claude read the whole PDF aren't answers.
    messages = [m for m in rows if not m.tool_calls]

    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=messages,
    )


@router.delete(
    "/{document_id}/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation_endpoint(
    document_id: uuid.UUID,
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_document(document_id, current_user, db)
    if delete_conversation(conversation_id, document_id, current_user.id, db) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that conversation. It may have been deleted.",
        )
    return None


@router.post("/{document_id}/stream")
def chat_with_document_stream(
    document_id: uuid.UUID,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Streaming chat via Server-Sent Events.

    The request is checked (and an edit applied) before the stream starts,
    so a bad edit or tag comes back as a plain 400.
    """
    prepared = _prepare(document_id, chat_request, current_user, db)

    def event_generator():
        for event in ask_document_stream(prepared, db):
            yield f"data: {json_module.dumps(event)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
