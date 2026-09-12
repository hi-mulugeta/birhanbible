"""
Shared helpers for admin endpoints.
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session


def err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error_am": am, "error_en": en},
    )


def get_or_404(db: Session, model, pk, am: str, en: str):
    obj = db.get(model, pk)
    if not obj:
        raise err(404, am, en)
    return obj


def duplicate_check(db: Session, model, field: str, value, am: str, en: str):
    """Raises 409 if a row with `field == value` already exists."""
    existing = db.query(model).filter(getattr(model, field) == value).first()
    if existing:
        raise err(409, am, en)
