import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    conversation_id: Optional[uuid.UUID] = None
    # Edit and resend: this earlier question of the conversation, and every
    # message after it, are replaced by `question` and its new answer.
    edit_message_id: Optional[uuid.UUID] = None
    # Tag: an earlier question or answer of the conversation that this
    # question is about.
    reply_to_message_id: Optional[uuid.UUID] = None


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: Optional[str] = None
    conversation_id: uuid.UUID
    reply_to_id: Optional[uuid.UUID] = None
    sources: Optional[list[str]] = None
    created_at: datetime


# Backwards-compatible aliases for the previous misspelled names.
ChatMessageResoponse = ChatMessageResponse


class ChatResponse(BaseModel):
    answer: str
    conversation_id: uuid.UUID
    sources: list[str]
    user_message_id: uuid.UUID
    assistant_message_id: Optional[uuid.UUID] = None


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
