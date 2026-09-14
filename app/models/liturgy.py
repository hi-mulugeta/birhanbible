from datetime import date, datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Date,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.db.base import Base


class LectionaryReading(Base):
    """
    A set of readings for a specific liturgical day.
    Stores both Gregorian (fast lookup) and Ethiopian (recurring) forms.
    """

    __tablename__ = "lectionary_readings"

    id = Column(BigInteger, primary_key=True)
    gregorian_date = Column(Date, nullable=False, index=True)
    ethiopian_year = Column(Integer, nullable=False)
    ethiopian_month = Column(Integer, nullable=False)
    ethiopian_day = Column(Integer, nullable=False)
    ethiopian_month_name = Column(String(40), nullable=False)

    title_am = Column(String(200))  # e.g. "የዕለቱ ምንባቦች"
    description_am = Column(Text)

    # Verse ranges as JSON: [{"kind":"epistle","book_slug":"romans",
    #                         "chapter":8,"start":1,"end":11}, ...]
    readings_json = Column(Text, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("gregorian_date", name="uq_lectionary_reading_date"),
        Index(
            "ix_lectionary_ethiopian",
            "ethiopian_year",
            "ethiopian_month",
            "ethiopian_day",
        ),
    )


class VerseOfDay(Base):
    __tablename__ = "verses_of_day"

    id = Column(BigInteger, primary_key=True)
    gregorian_date = Column(Date, nullable=False, unique=True, index=True)
    ethiopian_year = Column(Integer, nullable=False)
    ethiopian_month = Column(Integer, nullable=False)
    ethiopian_day = Column(Integer, nullable=False)

    verse_id = Column(BigInteger, ForeignKey("verses.id", ondelete="SET NULL"))
    reflection_am = Column(Text)  # short editorial note
    commentary_id = Column(
        BigInteger, ForeignKey("commentaries.id", ondelete="SET NULL")
    )

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    verse = relationship("Verse")
    commentary = relationship("Commentary")


class Saint(Base):
    """
    A saint commemorated in the Ethiopian Synaxarium.
    One row per saint per commemoration day — saints can appear on
    multiple dates.
    """

    __tablename__ = "saints"

    id = Column(BigInteger, primary_key=True)
    slug = Column(String(150), nullable=False, index=True)
    name_am = Column(String(200), nullable=False)
    name_en = Column(String(200))
    title_am = Column(String(200))  # e.g. "ሐዋርያ", "ሰማዕት"
    short_bio_am = Column(Text)
    long_bio_am = Column(Text)
    image_url = Column(String(500))

    # Commemoration — Ethiopian calendar is canonical for saints
    ethiopian_month = Column(Integer, nullable=False)
    ethiopian_day = Column(Integer, nullable=False)

    is_feast = Column(
        Boolean, default=False, server_default="false", nullable=False
    )  # breaks the fast if true

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "slug",
            "ethiopian_month",
            "ethiopian_day",
            name="uq_saint_slug_commemoration",
        ),
        Index("ix_saints_ethiopian_date", "ethiopian_month", "ethiopian_day"),
    )


class Prayer(Base):
    """
    A traditional prayer (daily, devotional, or liturgical).
    Kept simple: content in Amharic, optional transliteration/English,
    a category, and an optional source attribution.
    """

    __tablename__ = "prayers"

    id = Column(Integer, primary_key=True)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    title_am = Column(String(200), nullable=False)
    title_en = Column(String(200))
    category = Column(
        String(50)
    )  # morning | evening | eucharist | marian | intercession | other
    body_am = Column(Text, nullable=False)
    body_transliteration = Column(Text)
    body_en = Column(Text)
    source_am = Column(String(200))  # e.g. "የቅዱስ ዮሐንስ አፈወርቅ ጸሎት"

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (Index("ix_prayers_category", "category"),)


class FeastDay(Base):
    """
    A specific feast or fast-breaking day that overrides the rules-based
    fasting calculation (the second half of the hybrid system).

    Kinds:
      - 'feast'        → breaks the fast (e.g. Christmas, Epiphany, Easter)
      - 'fast_start'   → starts a fast period not covered by rules
      - 'fast_end'     → ends a fast period
      - 'holy_day'     → significant but doesn't break the fast
    """

    __tablename__ = "feast_days"

    id = Column(BigInteger, primary_key=True)

    # Both representations, like lectionary_readings
    gregorian_date = Column(Date, nullable=True, index=True)
    ethiopian_year = Column(Integer, nullable=True)
    ethiopian_month = Column(Integer, nullable=False)
    ethiopian_day = Column(Integer, nullable=False)

    kind = Column(
        String(20), nullable=False
    )  # feast | fast_start | fast_end | holy_day
    name_am = Column(String(200), nullable=False)
    name_en = Column(String(200))
    description_am = Column(Text)

    breaks_fast = Column(Boolean, default=False, server_default="false", nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "ethiopian_month",
            "ethiopian_day",
            "name_am",
            name="uq_feast_ethiopian_name",
        ),
        Index("ix_feast_ethiopian_date", "ethiopian_month", "ethiopian_day"),
        Index("ix_feast_kind", "kind"),
    )
