"""
Response envelope schemas and pagination helper.

Used by endpoints that want to explicitly declare paginated responses,
e.g. `/api/users/me/bookmarks`, `/api/admin/audit-log`.

Note: the global `EnvelopeMiddleware` wraps any successful JSON response
that isn't already wrapped, so most endpoints don't need to use these
schemas — they're for endpoints that want the `meta` shape explicitly.
"""
from typing import Generic, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class ItemResponse(BaseModel, Generic[T]):
    data: T


class ListResponse(BaseModel, Generic[T]):
    data: list[T]
    total: int | None = None


class PageMeta(BaseModel):
    page: int
    per_page: int
    total: int
    pages: int
    has_next: bool
    has_prev: bool


class PageResponse(BaseModel, Generic[T]):
    data: list[T]
    meta: PageMeta


class OkResponse(BaseModel):
    data: dict = Field(default_factory=lambda: {"ok": True})


def paginate(page: int, per_page: int, total: int) -> PageMeta:
    """Compute PageMeta from raw pagination inputs."""
    pages = (total + per_page - 1) // per_page if per_page else 1
    return PageMeta(
        page=page,
        per_page=per_page,
        total=total,
        pages=pages,
        has_next=page < pages,
        has_prev=page > 1,
    )