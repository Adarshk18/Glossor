import uuid
import json as json_module

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from fastapi.responses import StreamingResponse
from app.core.deps import get_current_user
from app.database import get_db
from app.models import User, Document, ChatMessage
from app.schemas.chat import ChatRequest, ChatMessageResoponse, ConversationHistoryRespopnse, ChatResponse
from app.services.chat_service import ask_document, ask_document_stream


router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/{document_id}", response_model=ChatResponse)
def chat_with_document(
    document_id: uuid.UUID,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = (
        db.query(Document).filter(Document.id == document_id,
                                  Document.owner_id == current_user.id)
        .first()
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if document.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document is not ready for chat yet(status: {document.status}).",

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
    )


@router.get("/{document_id}/history/{conversation_id}", response_model=ConversationHistoryRespopnse)
def get_conversation_history(
    document_id: uuid.UUID,
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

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

    return ConversationHistoryRespopnse(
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
    """
    Streaming version of the chat endpoint. Returns Server-Sent Events
    (SSE) - the client reads a continuous stream of small JSON-encoded
    events instead of waiting for one complete response.
    """
    document = (
        db.query(Document)
        .filter(Document.id == document_id, Document.owner_id == current_user.id)
        .first()
    )
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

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
            # SSE format: each event is "data: <json>\n\n"
            yield f"data: {json_module.dumps(event)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")