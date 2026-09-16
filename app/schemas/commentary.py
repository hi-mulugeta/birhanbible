from pydantic import BaseModel, ConfigDict


class AuthorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_am: str
    name_en: str | None = None
    era: str | None = None
    birth_year: int | None = None
    death_year: int | None = None
    bio_am: str | None = None
    bio_en: str | None = None
    image_url: str | None = None
    ethiopian_venerated: bool


class CommentaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    verse_id: int
    author: AuthorOut | None = None
    source: str | None = None
    content_am: str
    excerpt_am: str | None = None
    word_count: int | None = None


class Pagination(BaseModel):
    page: int
    per_page: int
    total: int
    pages: int
    has_next: bool
    has_prev: bool


class VerseCommentariesOut(BaseModel):
    verse: dict
    commentaries: list[CommentaryOut]
    pagination: Pagination
