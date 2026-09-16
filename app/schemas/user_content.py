from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

# ---------- Notes ----------


class NoteCreate(BaseModel):
    verse_id: int
    content_am: str = Field(min_length=1)
    color: str = Field(default="yellow", max_length=20)


class NoteUpdate(BaseModel):
    content_am: str | None = Field(default=None, min_length=1)
    color: str | None = Field(default=None, max_length=20)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    verse_id: int
    content_am: str
    color: str
    created_at: datetime
    updated_at: datetime

    # Embedded verse reference
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int | None = None
    verse_number: int | None = None
    text_am: str | None = None


# ---------- Highlights ----------


class HighlightCreate(BaseModel):
    book_slug: str
    chapter: int = Field(ge=1)
    start_verse: int = Field(ge=1)
    end_verse: int = Field(ge=1)
    color: str = Field(default="yellow", max_length=20)


class HighlightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    book_id: int
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int
    start_verse: int
    end_verse: int
    color: str
    created_at: datetime


# ---------- Reading history ----------


class HistoryPing(BaseModel):
    book_slug: str
    chapter: int = Field(ge=1)


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    book_id: int
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int
    first_seen_at: datetime
    last_seen_at: datetime
    visit_count: int


# ---------- Stats ----------


class UserStats(BaseModel):
    bookmarks: int
    notes: int
    highlights: int
    chapters_read: int
    distinct_books_read: int
    current_streak_days: int
    longest_streak_days: int
