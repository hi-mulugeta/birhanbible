from datetime import datetime
from pydantic import BaseModel, EmailStr, ConfigDict, Field


class UserRegister(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8)
    display_name_am: str | None = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    username: str
    display_name_am: str | None = None
    role: str
    preferred_language: str
    created_at: datetime


class TokenOut(BaseModel):
    user: UserOut
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class BookmarkCreate(BaseModel):
    verse_id: int
    note_am: str | None = None


class BookmarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    verse_id: int
    note_am: str | None = None
    created_at: datetime

    # Embedded verse reference (populated by the endpoint, not the model)
    book_slug: str | None = None
    book_name_am: str | None = None
    chapter: int | None = None
    verse_number: int | None = None
    text_am: str | None = None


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
