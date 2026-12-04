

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

    # "user" (a question) or "assistant" (Claude's answer). Conversations
    # from before Claude read the whole PDF can also hold "tool" rows.
    role = Column(String, nullable=False)

    content = Column(Text, nullable=True)

    # Only set on rows from the old search-tool design; new rows leave
    # these empty and chat history skips rows that have tool_calls.
    tool_calls = Column(JSON, nullable=True)
    tool_call_id = Column(String, nullable=True)

    # On a question: the earlier message (question or answer) the user
    # tagged. Claude gets that message quoted ahead of the question.
    reply_to_id = Column(
        UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    # On an answer: the cited pages, "Page N: passage", shown under it.
    sources = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<ChatMessage id={self.id} role={self.role} conversation_id={self.conversation_id}>"