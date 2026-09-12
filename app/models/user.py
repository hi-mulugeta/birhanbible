from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    SmallInteger,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import relationship
from app.db.base import Base

USER_ROLES = ("reader", "contributor", "admin")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    display_name_am = Column(String(150))
    password_hash = Column(String(255), nullable=False)

    role = Column(String(20), nullable=False, default="reader", server_default="reader")

    preferred_language = Column(String(5), default="am")
    preferred_translation_id = Column(Integer, ForeignKey("translations.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    bookmarks = relationship(
        "Bookmark", back_populates="user", cascade="all, delete-orphan"
    )
    votes = relationship(
        "CommentaryVote", back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('reader', 'contributor', 'admin')",
            name="ck_user_role",
        ),
    )

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_contributor(self) -> bool:
        return self.role in ("contributor", "admin")


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    verse_id = Column(
        BigInteger, ForeignKey("verses.id", ondelete="CASCADE"), nullable=False
    )
    note_am = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="bookmarks")
    verse = relationship("Verse")

    __table_args__ = (
        UniqueConstraint("user_id", "verse_id", name="uq_user_verse_bookmark"),
    )


class CommentaryVote(Base):
    __tablename__ = "commentary_votes"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    commentary_id = Column(
        BigInteger, ForeignKey("commentaries.id", ondelete="CASCADE"), nullable=False
    )
    vote = Column(SmallInteger, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="votes")

    __table_args__ = (
        UniqueConstraint("user_id", "commentary_id", name="uq_user_commentary_vote"),
        CheckConstraint("vote IN (-1, 1)", name="ck_vote_value"),
    )
