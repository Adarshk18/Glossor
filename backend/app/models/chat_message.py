

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, DateTime, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    # Groups messages into a single chat thread. NOT a foreign key to
    # any table - it's just a shared identifier that multiple
    # ChatMessage rows carry in common, generated fresh (uuid4) when a
    # new conversation starts.
    conversation_id = Column(UUID(as_uuid=True), nullable=False, index=True)

    # Which document this conversation is grounded in.
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Which user this message belongs to - enforced so one user can
    # never read another user's chat history, even by guessing IDs.
    owner_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # "user" | "assistant" | "tool" - mirrors OpenAI's own role values
    # exactly, so stored history maps directly back into API calls.
    role = Column(String, nullable=False)

    # The message text. Nullable because an assistant message that is
    # PURELY a tool call can have no human-readable content at all.
    content = Column(Text, nullable=True)

    # If role == "assistant" and the model decided to call a function,
    # this stores the raw tool call payload as JSON.
    tool_calls = Column(JSON, nullable=True)

    # If role == "tool", which tool call this message is the result of.
    tool_call_id = Column(String, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<ChatMessage id={self.id} role={self.role} conversation_id={self.conversation_id}>"