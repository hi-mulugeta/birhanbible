from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class Translation(Base):
    __tablename__ = "translations"

    id = Column(Integer, primary_key=True)
    code = Column(String(20), unique=True, nullable=False)
    name_am = Column(String(200), nullable=False)
    name_en = Column(String(200))
    language = Column(String(10), nullable=False, default="am")
    script = Column(String(20), nullable=False, default="Ethiopic")
    year_published = Column(Integer)
    license = Column(String(100))


class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True)
    slug = Column(String(50), unique=True, nullable=False)
    name_am = Column(String(100), nullable=False)
    name_am_full = Column(String(200))
    name_en = Column(String(100), nullable=False)
    abbreviation_am = Column(String(20))
    testament = Column(String(2), nullable=False)
    position = Column(Integer, nullable=False)
    total_chapters = Column(Integer, nullable=False)
    is_deuterocanonical = Column(Boolean, default=False)
    ethiopian_only = Column(Boolean, default=False)

    verses = relationship("Verse", back_populates="book", lazy="selectin")

    __table_args__ = (Index("ix_books_testament_pos", "testament", "position"),)


class Verse(Base):
    __tablename__ = "verses"

    id = Column(BigInteger, primary_key=True)
    translation_id = Column(Integer, ForeignKey("translations.id"), nullable=False)
    book_id = Column(Integer, ForeignKey("books.id"), nullable=False)
    chapter = Column(Integer, nullable=False)
    verse_number = Column(Integer, nullable=False)
    text_am = Column(Text, nullable=False)
    text_plain = Column(Text)

    translation = relationship("Translation")
    book = relationship("Book", back_populates="verses")
    commentaries = relationship("Commentary", back_populates="verse", lazy="selectin")

    __table_args__ = (
        UniqueConstraint(
            "translation_id",
            "book_id",
            "chapter",
            "verse_number",
            name="uq_verse_lookup",
        ),
        Index("ix_verses_lookup", "book_id", "chapter", "verse_number"),
    )
