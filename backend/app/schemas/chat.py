import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    conversation_id: Optional[uuid.UUID] = None


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: Optional[str] = None
    conversation_id: uuid.UUID
    created_at: datetime


# Backwards-compatible aliases for the previous misspelled names.
ChatMessageResoponse = ChatMessageResponse


class ChatResponse(BaseModel):
    answer: str
    conversation_id: uuid.UUID
    sources: list[str]
    provider: str = "openai"


class ConversationHistoryResponse(BaseModel):
    conversation_id: uuid.UUID
    messages: list[ChatMessageResponse]


ConversationHistoryRespopnse = ConversationHistoryResponse


class ConversationSummary(BaseModel):
    conversation_id: uuid.UUID
    last_message_at: datetime
    preview: Optional[str] = None


class ConversationListResponse(BaseModel):
    conversations: list[ConversationSummary]
