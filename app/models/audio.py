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
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class ChapterAudio(Base):
    """
    Audio recording of a Bible chapter.

    One row per (translation, book, chapter). If `start_verse`/`end_verse`
    are set, it's a partial recording (e.g., only verses 1-10). Null in both
    = the whole chapter.
    """

    __tablename__ = "chapter_audio"

    id = Column(BigInteger, primary_key=True)
    translation_id = Column(
        Integer,
        ForeignKey("translations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    book_id = Column(
        Integer,
        ForeignKey("books.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chapter = Column(Integer, nullable=False, index=True)

    # Optional verse range (null = whole chapter)
    start_verse = Column(Integer, nullable=True)
    end_verse = Column(Integer, nullable=True)

    # Audio source
    url = Column(String(1000), nullable=False)
    format = Column(String(10), nullable=False, default="mp3")  # mp3 / m4a / ogg
    duration_seconds = Column(Integer, nullable=True)
    file_size_bytes = Column(BigInteger, nullable=True)

    # Metadata
    reciter_name_am = Column(String(200), nullable=True)
    reciter_name_en = Column(String(200), nullable=True)
    source_am = Column(String(300), nullable=True)  # attribution
    notes_am = Column(Text, nullable=True)

    # Publication state — admin can hide audio without deleting it
    is_published = Column(Boolean, default=True, server_default="true", nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    translation = relationship("Translation")
    book = relationship("Book")

    __table_args__ = (
        UniqueConstraint(
            "translation_id",
            "book_id",
            "chapter",
            "start_verse",
            "end_verse",
            name="uq_chapter_audio_scope",
        ),
        Index("ix_chapter_audio_book_chapter", "book_id", "chapter"),
        Index("ix_chapter_audio_published", "is_published"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "translation_code": self.translation.code if self.translation else None,
            "book_slug": self.book.slug if self.book else None,
            "book_name_am": self.book.name_am if self.book else None,
            "chapter": self.chapter,
            "start_verse": self.start_verse,
            "end_verse": self.end_verse,
            "url": self.url,
            "format": self.format,
            "duration_seconds": self.duration_seconds,
            "file_size_bytes": self.file_size_bytes,
            "reciter_name_am": self.reciter_name_am,
            "reciter_name_en": self.reciter_name_en,
            "source_am": self.source_am,
            "notes_am": self.notes_am,
            "is_published": self.is_published,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
