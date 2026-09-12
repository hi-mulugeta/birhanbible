from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
)
from app.db.base import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    user_email = Column(String(255))  # snapshot at time of action
    action = Column(String(20), nullable=False)  # create / update / delete
    entity = Column(String(50), nullable=False)  # translation, book, verse, ...
    entity_id = Column(String(50))  # stringified pk
    changes = Column(Text)  # JSON-encoded diff
    ip_address = Column(String(45))
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
