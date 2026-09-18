from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ChapterAudioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    translation_code: str | None = None
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int
    start_verse: int | None = None
    end_verse: int | None = None
    url: str
    format: str
    duration_seconds: int | None = None
    file_size_bytes: int | None = None
    reciter_name_am: str | None = None
    reciter_name_en: str | None = None
    source_am: str | None = None
    notes_am: str | None = None
    is_published: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ChapterAudioCreate(BaseModel):
    translation_code: str = Field(default="AMH1954", max_length=20)
    book_slug: str
    chapter: int = Field(ge=1)
    start_verse: int | None = Field(default=None, ge=1)
    end_verse: int | None = Field(default=None, ge=1)
    url: str = Field(min_length=5, max_length=1000)
    format: str = Field(default="mp3", max_length=10)
    duration_seconds: int | None = Field(default=None, ge=0)
    file_size_bytes: int | None = Field(default=None, ge=0)
    reciter_name_am: str | None = Field(default=None, max_length=200)
    reciter_name_en: str | None = Field(default=None, max_length=200)
    source_am: str | None = Field(default=None, max_length=300)
    notes_am: str | None = None
    is_published: bool = True


class ChapterAudioUpdate(BaseModel):
    url: str | None = Field(default=None, min_length=5, max_length=1000)
    format: str | None = Field(default=None, max_length=10)
    duration_seconds: int | None = Field(default=None, ge=0)
    file_size_bytes: int | None = Field(default=None, ge=0)
    reciter_name_am: str | None = Field(default=None, max_length=200)
    reciter_name_en: str | None = Field(default=None, max_length=200)
    source_am: str | None = Field(default=None, max_length=300)
    notes_am: str | None = None
    is_published: bool | None = None
