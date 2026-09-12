from pydantic import BaseModel, ConfigDict


class TranslationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name_am: str
    name_en: str | None = None
    language: str
    script: str


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_am: str
    name_am_full: str | None = None
    name_en: str
    abbreviation_am: str | None = None
    testament: str
    position: int
    total_chapters: int
    is_deuterocanonical: bool
    ethiopian_only: bool
    position_ethiopic: str | None = None


class VerseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    book: str | None = None
    book_name_am: str | None = None
    chapter: int
    verse_number: int
    text_am: str
    verse_number_ethiopic: str | None = None
    chapter_ethiopic: str | None = None
    commentary_count: int | None = None


class ChapterOut(BaseModel):
    book: BookOut
    chapter: int
    chapter_ethiopic: str | None = None
    translation: TranslationOut
    verses: list[VerseOut]
