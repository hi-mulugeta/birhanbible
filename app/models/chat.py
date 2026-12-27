from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ChatSession(Base):
    """Persistent visitor chat session linked to the Telegram relay."""

    __tablename__ = "sessions"

    session_id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_visitor_message_at = Column(DateTime(timezone=True), nullable=True)
    last_operator_reply_at = Column(DateTime(timezone=True), nullable=True)
    notified_at = Column(DateTime(timezone=True), nullable=True)
    email = Column(String(255), nullable=True)

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at.asc()",
    )


class ChatMessage(Base):
    """Individual visitor or operator message in a chat session."""

    __tablename__ = "messages"

    id = Column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    session_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    direction = Column(String(16), nullable=False)
    text = Column(Text, nullable=False)
    source = Column(String(16), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    retracted = Column(Boolean, default=False, server_default="false", nullable=False)
    telegram_message_id = Column(BigInteger, nullable=True, unique=True)

    session = relationship("ChatSession", back_populates="messages")

    __table_args__ = (
        CheckConstraint(
            "direction IN ('visitor', 'operator')",
            name="ck_messages_direction",
        ),
        CheckConstraint(
            "source IN ('visitor', 'operator')",
            name="ck_messages_source",
        ),
        Index("ix_messages_session_created", "session_id", "created_at"),
    )
