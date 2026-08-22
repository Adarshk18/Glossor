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
from app.services.chat_service import ask_document, ask_document_stream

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
            detail="Document not found.",
        )
    return document


@router.post("/{document_id}", response_model=ChatResponse)
def chat_with_document(
    document_id: uuid.UUID,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = _get_owned_document(document_id, current_user, db)

    if document.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document is not ready for chat yet (status: {document.status}).",
        )

    result = ask_document(
        question=chat_request.question,
        document_id=document.id,
        owner_id=current_user.id,
        conversation_id=chat_request.conversation_id,
        db=db,
    )
    return ChatResponse(
        answer=result["answer"],
        conversation_id=result["conversation_id"],
        sources=result["sources"],
        provider=result.get("provider", "openai"),
    )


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

    messages = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.owner_id == current_user.id,
            ChatMessage.role.in_(["user", "assistant"]),
            ChatMessage.content.isnot(None),
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )

    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=messages,
    )


@router.post("/{document_id}/stream")
def chat_with_document_stream(
    document_id: uuid.UUID,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Streaming chat via Server-Sent Events."""
    document = _get_owned_document(document_id, current_user, db)

    if document.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document is not ready for chat yet (status: {document.status}).",
        )

    def event_generator():
        for event in ask_document_stream(
            question=chat_request.question,
            document_id=document.id,
            owner_id=current_user.id,
            conversation_id=chat_request.conversation_id,
            db=db,
        ):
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
