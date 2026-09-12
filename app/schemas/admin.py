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


# ---------- Authors ----------


class AuthorCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=150)
    name_am: str = Field(min_length=1, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    name_original: str | None = Field(default=None, max_length=200)
    era: str | None = Field(default=None, max_length=50)
    birth_year: int | None = None
    death_year: int | None = None
    bio_am: str | None = None
    bio_en: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    ethiopian_venerated: bool = False


class AuthorUpdate(BaseModel):
    name_am: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    name_original: str | None = Field(default=None, max_length=200)
    era: str | None = Field(default=None, max_length=50)
    birth_year: int | None = None
    death_year: int | None = None
    bio_am: str | None = None
    bio_en: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    ethiopian_venerated: bool | None = None


# ---------- Commentary sources ----------


class CommentarySourceCreate(BaseModel):
    title_am: str = Field(min_length=1, max_length=300)
    title_en: str | None = Field(default=None, max_length=300)
    author_id: int | None = None
    source_type: str | None = Field(default=None, max_length=50)
    original_language: str | None = Field(default=None, max_length=30)
    translator_am: str | None = Field(default=None, max_length=200)
    publication_info: str | None = None


class CommentarySourceUpdate(BaseModel):
    title_am: str | None = Field(default=None, max_length=300)
    title_en: str | None = Field(default=None, max_length=300)
    author_id: int | None = None
    source_type: str | None = Field(default=None, max_length=50)
    original_language: str | None = Field(default=None, max_length=30)
    translator_am: str | None = Field(default=None, max_length=200)
    publication_info: str | None = None


class CommentarySourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title_am: str
    title_en: str | None = None
    author_id: int | None = None
    source_type: str | None = None
    original_language: str | None = None
    translator_am: str | None = None


# ---------- Commentaries ----------


class CommentaryCreate(BaseModel):
    verse_id: int
    author_id: int | None = None
    source_id: int | None = None
    content_am: str = Field(min_length=1)
    content_original: str | None = None
    excerpt_am: str | None = None
    is_verified: bool = False


class CommentaryUpdate(BaseModel):
    author_id: int | None = None
    source_id: int | None = None
    content_am: str | None = Field(default=None, min_length=1)
    content_original: str | None = None
    excerpt_am: str | None = None
    is_verified: bool | None = None


class CommentaryBulkCreate(BaseModel):
    """Bulk-insert commentaries for a range of verses in one chapter."""

    book_slug: str
    chapter: int = Field(ge=1)
    translation_code: str = "AMH1954"
    author_slug: str | None = None
    source_id: int | None = None
    is_verified: bool = False
    commentaries: list[
        dict
    ]  # [{"verse": 1, "content_am": "...", "excerpt_am": "..."}, ...]
