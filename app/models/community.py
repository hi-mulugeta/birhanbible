from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class VerseComment(Base):
    """
    A user-authored comment attached to a verse.
    Supports one level of replies via parent_id.
    """

    __tablename__ = "verse_comments"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verse_id = Column(
        BigInteger,
        ForeignKey("verses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_id = Column(
        BigInteger,
        ForeignKey("verse_comments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    content_am = Column(Text, nullable=False)
    is_hidden = Column(Boolean, default=False, server_default="false", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    user = relationship("User")
    verse = relationship("Verse")
    parent = relationship("VerseComment", remote_side=[id], back_populates="replies")
    replies = relationship(
        "VerseComment", back_populates="parent", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_verse_comments_verse_created", "verse_id", "created_at"),
    )
