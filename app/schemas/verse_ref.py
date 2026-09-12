from pydantic import BaseModel


class VerseRef(BaseModel):
    """Normalized verse reference used across the API."""

    book_slug: str
    book_name_am: str
    book_name_en: str
    chapter: int
    verse_number: int
    verse_number_ethiopic: str | None = None
