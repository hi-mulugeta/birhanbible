from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict

# ---------- Lectionary ----------


class ReadingSpec(BaseModel):
    kind: str = Field(..., description="epistle | gospel | psalm | ot | torah")
    book_slug: str
    chapter: int = Field(ge=1)
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class LectionaryReadingOut(BaseModel):
    id: int
    gregorian_date: date
    ethiopian_year: int
    ethiopian_month: int
    ethiopian_day: int
    ethiopian_month_name: str
    title_am: str | None = None
    description_am: str | None = None
    readings: list[dict]  # each expanded with verse text + book names


class LectionaryReadingCreate(BaseModel):
    gregorian_date: date
    title_am: str | None = None
    description_am: str | None = None
    readings: list[ReadingSpec] = Field(min_length=1)


# ---------- Verse of day ----------


class VerseOfDayOut(BaseModel):
    id: int
    gregorian_date: date
    ethiopian_year: int
    ethiopian_month: int
    ethiopian_day: int
    ethiopian_month_name: str
    verse_id: int | None = None
    verse_number: int | None = None
    verse_number_ethiopic: str | None = None
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int | None = None
    text_am: str | None = None
    reflection_am: str | None = None
    commentary_id: int | None = None


class VerseOfDayCreate(BaseModel):
    gregorian_date: date
    verse_id: int
    reflection_am: str | None = None
    commentary_id: int | None = None


# ---------- Saints ----------


class SaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_am: str
    name_en: str | None = None
    title_am: str | None = None
    short_bio_am: str | None = None
    long_bio_am: str | None = None
    image_url: str | None = None
    ethiopian_month: int
    ethiopian_day: int
    is_feast: bool


class SaintCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=150)
    name_am: str = Field(min_length=1, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    title_am: str | None = Field(default=None, max_length=200)
    short_bio_am: str | None = None
    long_bio_am: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    ethiopian_month: int = Field(ge=1, le=13)
    ethiopian_day: int = Field(ge=1, le=30)
    is_feast: bool = False


class SaintUpdate(BaseModel):
    name_am: str | None = None
    name_en: str | None = None
    title_am: str | None = None
    short_bio_am: str | None = None
    long_bio_am: str | None = None
    image_url: str | None = None
    is_feast: bool | None = None
