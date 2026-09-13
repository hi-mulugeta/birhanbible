from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

# ---------- Cross-references ----------


class CrossReferenceOut(BaseModel):
    id: int
    target_verse_id: int
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int | None = None
    verse_number: int | None = None
    text_am: str | None = None
    relation: str
    weight: int
    note_am: str | None = None


class CrossReferenceCreate(BaseModel):
    source_verse_id: int
    target_verse_id: int
    relation: str = Field(default="cross_reference", max_length=30)
    weight: int = Field(default=1, ge=0, le=10)
    note_am: str | None = None


# ---------- Topics ----------


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_am: str
    name_en: str | None = None
    description_am: str | None = None
    description_en: str | None = None


class TopicCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=100)
    name_am: str = Field(min_length=1, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    description_am: str | None = None
    description_en: str | None = None


class TopicUpdate(BaseModel):
    name_am: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    description_am: str | None = None
    description_en: str | None = None


class TopicVerseOut(BaseModel):
    verse_id: int
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int | None = None
    verse_number: int | None = None
    text_am: str | None = None
    rank: int


class TopicAttach(BaseModel):
    verse_ids: list[int] = Field(min_length=1)
    rank: int = 0


# ---------- Tags ----------


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_am: str
    name_en: str | None = None


class TagCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=80)
    name_am: str = Field(min_length=1, max_length=120)
    name_en: str | None = Field(default=None, max_length=120)


class VerseTagOut(BaseModel):
    verse_id: int
    tag: TagOut


class VerseTagAttach(BaseModel):
    tag_slugs: list[str] = Field(min_length=1)
