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


class CrossReference(Base):
    """
    A directed link from one verse to another.
    Stored once per direction; queries do a UNION ALL if both directions
    are desired.
    """

    __tablename__ = "cross_references"

    id = Column(BigInteger, primary_key=True)
    source_verse_id = Column(
        BigInteger,
        ForeignKey("verses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_verse_id = Column(
        BigInteger,
        ForeignKey("verses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relation = Column(
        String(30), default="cross_reference", server_default="cross_reference"
    )
    # relation values: 'cross_reference' | 'parallel' | 'quotation' | 'allusion'
    weight = Column(Integer, default=1, server_default="1")
    note_am = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    source_verse = relationship("Verse", foreign_keys=[source_verse_id])
    target_verse = relationship("Verse", foreign_keys=[target_verse_id])

    __table_args__ = (
        UniqueConstraint(
            "source_verse_id",
            "target_verse_id",
            "relation",
            name="uq_cross_ref_source_target_relation",
        ),
        Index("ix_cross_refs_relation", "relation"),
    )


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    name_am = Column(String(200), nullable=False)
    name_en = Column(String(200))
    description_am = Column(Text)
    description_en = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    verses = relationship(
        "TopicVerse", back_populates="topic", cascade="all, delete-orphan"
    )


class TopicVerse(Base):
    """Join table: which verses belong to which topic."""

    __tablename__ = "topic_verses"

    topic_id = Column(
        Integer, ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    verse_id = Column(
        BigInteger, ForeignKey("verses.id", ondelete="CASCADE"), primary_key=True
    )
    rank = Column(Integer, default=0, server_default="0")

    topic = relationship("Topic", back_populates="verses")
    verse = relationship("Verse")

    __table_args__ = (Index("ix_topic_verses_topic_rank", "topic_id", "rank"),)


class Tag(Base):
    """Freeform keyword tags on verses."""

    __tablename__ = "tags"

    id = Column(Integer, primary_key=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    name_am = Column(String(120), nullable=False)
    name_en = Column(String(120))

    verses = relationship(
        "VerseTag", back_populates="tag", cascade="all, delete-orphan"
    )


class VerseTag(Base):
    __tablename__ = "verse_tags"

    verse_id = Column(
        BigInteger, ForeignKey("verses.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id = Column(
        Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )

    verse = relationship("Verse")
    tag = relationship("Tag", back_populates="verses")
