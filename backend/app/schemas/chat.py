import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ChatRequest(BaseModel):
    question: str
    conversation_id: Optional[uuid.UUID] = None


class ChatMessageResoponse(BaseModel):
    id: uuid.UUID
    role: str
    content: Optional[str] = None
    conversation_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


class ChatResponse(BaseModel):
    answer: str
    conversation_id: uuid.UUID
    sources: list[str]


class ConversationHistoryRespopnse(BaseModel):
    conversation_id: uuid.UUID
    messages: list[ChatMessageResoponse]
