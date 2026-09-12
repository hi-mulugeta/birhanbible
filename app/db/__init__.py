from app.db.base import Base
from app.db.session import engine, SessionLocal, get_db

# Import all models AFTER Base is defined so they can register with it.
# This makes `from app.db import Base; Base.metadata.tables` list every table.
from app.models import (  # noqa: E402,F401
    bible,
    commentary,
    user,
    audit,
)

__all__ = ["Base", "engine", "SessionLocal", "get_db"]
