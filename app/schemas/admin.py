"""
Schemas for admin CRUD endpoints.
"""

from pydantic import BaseModel, Field, ConfigDict

# ---------- Translations ----------


class TranslationCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name_am: str = Field(min_length=1, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    language: str = Field(default="am", max_length=10)
    script: str = Field(default="Ethiopic", max_length=20)
    year_published: int | None = None
    license: str | None = Field(default=None, max_length=100)


class TranslationUpdate(BaseModel):
    name_am: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=10)
    script: str | None = Field(default=None, max_length=20)
    year_published: int | None = None
    license: str | None = Field(default=None, max_length=100)


# ---------- Books ----------


class BookCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=50)
    name_am: str = Field(min_length=1, max_length=100)
    name_am_full: str | None = Field(default=None, max_length=200)
    name_en: str = Field(min_length=1, max_length=100)
    abbreviation_am: str | None = Field(default=None, max_length=20)
    testament: str = Field(pattern="^(OT|NT)$")
    position: int = Field(ge=1)
    total_chapters: int = Field(ge=1)
    is_deuterocanonical: bool = False
    ethiopian_only: bool = False


class BookUpdate(BaseModel):
    name_am: str | None = Field(default=None, max_length=100)
    name_am_full: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=100)
    abbreviation_am: str | None = Field(default=None, max_length=20)
    testament: str | None = Field(default=None, pattern="^(OT|NT)$")
    position: int | None = Field(default=None, ge=1)
    total_chapters: int | None = Field(default=None, ge=1)
    is_deuterocanonical: bool | None = None
    ethiopian_only: bool | None = None


# ---------- Verses ----------


class VerseCreate(BaseModel):
    translation_code: str = Field(description="e.g. AMH1954")
    book_slug: str
    chapter: int = Field(ge=1)
    verse_number: int = Field(ge=1)
    text_am: str = Field(min_length=1)


class VerseBulkCreate(BaseModel):
    translation_code: str
    book_slug: str
    chapter: int = Field(ge=1)
    verses: list[dict]  # [{"verse": 1, "text": "..."}, ...]


class VerseUpdate(BaseModel):
    text_am: str | None = Field(default=None, min_length=1)


# ---------- Responses ----------


class DeleteResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    deleted: bool = True
    id: int | None = None
    note: str | None = None
