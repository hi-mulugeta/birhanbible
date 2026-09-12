from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Boolean,
    ForeignKey,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class Author(Base):
    __tablename__ = "authors"

    id = Column(Integer, primary_key=True)
    slug = Column(String(150), unique=True, nullable=False)
    name_am = Column(String(200), nullable=False)
    name_en = Column(String(200))
    name_original = Column(String(200))
    era = Column(String(50))
    birth_year = Column(Integer)
    death_year = Column(Integer)
    bio_am = Column(Text)
    bio_en = Column(Text)
    image_url = Column(String(500))
    ethiopian_venerated = Column(Boolean, default=False)


class CommentarySource(Base):
    __tablename__ = "commentary_sources"

    id = Column(Integer, primary_key=True)
    title_am = Column(String(300), nullable=False)
    title_en = Column(String(300))
    author_id = Column(Integer, ForeignKey("authors.id"))
    source_type = Column(String(50))
    original_language = Column(String(30))
    translator_am = Column(String(200))
    publication_info = Column(Text)

    author = relationship("Author")


class Commentary(Base):
    __tablename__ = "commentaries"

    id = Column(BigInteger, primary_key=True)
    verse_id = Column(BigInteger, ForeignKey("verses.id", ondelete="CASCADE"))
    author_id = Column(Integer, ForeignKey("authors.id"))
    source_id = Column(Integer, ForeignKey("commentary_sources.id"))
    content_am = Column(Text, nullable=False)
    content_original = Column(Text)
    excerpt_am = Column(Text)
    word_count = Column(Integer)
    is_verified = Column(Boolean, default=False, server_default="false", nullable=False)

    verse = relationship("Verse", back_populates="commentaries")
    author = relationship("Author")
    source = relationship("CommentarySource")
