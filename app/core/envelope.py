"""
Response envelope helpers.
"""

from typing import Generic, TypeVar
from pydantic import BaseModel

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


def paginate(page: int, per_page: int, total: int) -> PageMeta:
    pages = (total + per_page - 1) // per_page if per_page else 1
    return PageMeta(
        page=page,
        per_page=per_page,
        total=total,
        pages=pages,
        has_next=page < pages,
        has_prev=page > 1,
    )
