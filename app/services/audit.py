"""
Audit log helper.
Every write endpoint should call `record(...)` after a successful commit.
"""

import json
from typing import Any
from fastapi import Request
from sqlalchemy.orm import Session
from app.models.audit import AuditLog
from app.models.user import User


def _diff(before: dict | None, after: dict | None) -> dict:
    """Compute a small diff: {'field': {'from': x, 'to': y}}."""
    if before is None:
        return {"created": after}
    if after is None:
        return {"deleted": before}
    changes = {}
    for k, v in after.items():
        old = before.get(k, None)
        if old != v:
            changes[k] = {"from": old, "to": v}
    return changes


def record(
    db: Session,
    *,
    user: User | None,
    action: str,  # 'create' | 'update' | 'delete'
    entity: str,  # 'translation' | 'book' | 'verse' | ...
    entity_id: int | str | None,
    before: dict | None,
    after: dict | None,
    request: Request | None = None,
) -> None:
    """Write one audit row. Does NOT commit; the caller commits."""
    ip = None
    if request is not None:
        ip = request.client.host if request.client else None

    db.add(
        AuditLog(
            user_id=user.id if user else None,
            user_email=user.email if user else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            changes=json.dumps(_diff(before, after), ensure_ascii=False, default=str),
            ip_address=ip,
        )
    )


def snapshot(obj: Any, fields: list[str]) -> dict:
    """Pick a subset of fields for before/after comparison."""
    return {f: getattr(obj, f, None) for f in fields}
