from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """All models inherit from this Base."""

    pass


# Import all models here so Alembic autogenerate sees them
from app.models import bible, commentary, user  # noqa: E402,F401
