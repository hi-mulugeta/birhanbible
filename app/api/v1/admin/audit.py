from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.audit import AuditLog
from app.schemas.envelope import PageResponse, paginate
from app.core.deps import require_admin

router = APIRouter(prefix="/audit-log", tags=["Admin · Audit"])


class _AuditItem:
    pass


@router.get("", dependencies=[Depends(require_admin)], response_model=dict)
def list_audit(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    entity: str | None = Query(None),
    action: str | None = Query(None, pattern="^(create|update|delete)$"),
    user_email: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """List audit log entries. Admin only."""
    q = db.query(AuditLog)
    if entity:
        q = q.filter(AuditLog.entity == entity)
    if action:
        q = q.filter(AuditLog.action == action)
    if user_email:
        q = q.filter(AuditLog.user_email == user_email)

    total = q.count()
    items = (
        q.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return {
        "data": [
            {
                "id": a.id,
                "user_email": a.user_email,
                "action": a.action,
                "entity": a.entity,
                "entity_id": a.entity_id,
                "changes": a.changes,
                "ip_address": a.ip_address,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in items
        ],
        "meta": paginate(page, per_page, total).model_dump(),
    }
