from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class VerseNote(Base):
    """
    Freeform user note attached to a single verse.
    Notes are per-verse by design (YouVersion-style sticky notes).
    An optional color is purely cosmetic.
    """

    __tablename__ = "verse_notes"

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
    content_am = Column(Text, nullable=False)
    color = Column(String(20), default="yellow", server_default="yellow")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    user = relationship("User")
    verse = relationship("Verse")

    __table_args__ = (Index("ix_verse_notes_user_verse", "user_id", "verse_id"),)


class Highlight(Base):
    """
    A colored span of one or more verses (possibly crossing chapters
    in the same book — we enforce same-book/same-chapter here to keep
    the UI simple; relax later if needed).
    """

    __tablename__ = "highlights"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id = Column(
        Integer, ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter = Column(Integer, nullable=False)
    start_verse = Column(Integer, nullable=False)
    end_verse = Column(Integer, nullable=False)
    color = Column(
        String(20), nullable=False, default="yellow", server_default="yellow"
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")
    book = relationship("Book")

    __table_args__ = (
        Index("ix_highlights_user_book_ch", "user_id", "book_id", "chapter"),
    )


class ReadingHistory(Base):
    """
    Chapter-level reading history.
    One row per (user, book, chapter) with first/last seen timestamps
    and a visit count. Small table, powers streaks + continue-reading.
    """

    __tablename__ = "reading_history"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id = Column(
        Integer, ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter = Column(Integer, nullable=False)
    first_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    visit_count = Column(Integer, default=1, server_default="1", nullable=False)

    user = relationship("User")
    book = relationship("Book")

    __table_args__ = (
        UniqueConstraint(
            "user_id", "book_id", "chapter", name="uq_reading_history_user_book_chapter"
        ),
        Index("ix_reading_history_user_last", "user_id", "last_seen_at"),
    )
