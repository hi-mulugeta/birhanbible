from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class SessionCreateRequest(BaseModel):
    session_id: Optional[str] = None
    email: Optional[str] = Field(default=None, max_length=255)


class SessionOut(BaseModel):
    session_id: str


class ChatMessageOut(BaseModel):
    id: int
    session_id: str
    direction: Literal["visitor", "operator"]
    text: str
    source: Literal["visitor", "operator"]
    created_at: datetime
    retracted: bool


class MessageListOut(BaseModel):
    session_id: str
    messages: list[ChatMessageOut]


class VisitorMessageCreate(BaseModel):
    session_id: str
    text: str = Field(min_length=1, max_length=4000)
    email: Optional[str] = Field(default=None, max_length=255)
    context_ref: Optional[str] = Field(default=None, max_length=200)
    context_quote: Optional[str] = Field(default=None, max_length=1500)
    page_url: Optional[str] = Field(default=None, max_length=500)


class VisitorMessageOut(BaseModel):
    message: ChatMessageOut
    forwarded: bool


class TelegramWebhookOut(BaseModel):
    ok: bool = True
    ignored: bool = False
    reason: Optional[str] = None
    message: Optional[ChatMessageOut] = None
