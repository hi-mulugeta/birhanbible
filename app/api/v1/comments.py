from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Verse
from app.models.user import User
from app.models.community import VerseComment
from app.schemas.community import (
    CommentCreate,
    CommentUpdate,
    CommentOut,
    CommentAuthor,
    CommentAdminOut,
)
from app.schemas.envelope import PageResponse, paginate
from app.core.deps import get_current_user, require_admin
from app.services.audit import record

router = APIRouter(tags=["Comments"])


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error_am": am, "error_en": en})


def _author(u: User | None) -> CommentAuthor | None:
    if not u:
        return None
    return CommentAuthor(
        id=u.id, username=u.username, display_name_am=u.display_name_am
    )


def _to_out(c: VerseComment, current: User | None, reply_count: int = 0) -> CommentOut:
    return CommentOut(
        id=c.id,
        verse_id=c.verse_id,
        parent_id=c.parent_id,
        author=_author(c.user),
        content_am=c.content_am,
        is_hidden=c.is_hidden,
        is_mine=bool(current and current.id == c.user_id),
        created_at=c.created_at,
        updated_at=c.updated_at,
        reply_count=reply_count,
    )


# ---------- Public reads ----------


@router.get("/verses/{verse_id}/comments", response_model=PageResponse[CommentOut])
def list_comments(
    verse_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    include_hidden: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Top-level comments for a verse (replies fetched per-comment)."""
    verse = db.get(Verse, verse_id)
    if not verse:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    q = db.query(VerseComment).filter(
        VerseComment.verse_id == verse_id,
        VerseComment.parent_id.is_(None),
    )
    if not include_hidden:
        q = q.filter(VerseComment.is_hidden.is_(False))

    total = q.count()
    items = (
        q.order_by(VerseComment.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    # reply counts (one query, no N+1)
    from sqlalchemy import func

    ids = [c.id for c in items]
    reply_counts = {}
    if ids:
        rows = (
            db.query(VerseComment.parent_id, func.count(VerseComment.id))
            .filter(VerseComment.parent_id.in_(ids))
            .group_by(VerseComment.parent_id)
            .all()
        )
        reply_counts = {pid: cnt for pid, cnt in rows}

    return PageResponse[CommentOut](
        data=[_to_out(c, None, reply_counts.get(c.id, 0)) for c in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/comments/{comment_id}/replies", response_model=list[CommentOut])
def list_replies(
    comment_id: int,
    db: Session = Depends(get_db),
):
    parent = db.get(VerseComment, comment_id)
    if not parent:
        raise _err(404, "አስተያየቱ አልተገኘም", "Comment not found")
    replies = (
        db.query(VerseComment)
        .filter(VerseComment.parent_id == comment_id, VerseComment.is_hidden.is_(False))
        .order_by(VerseComment.created_at.asc())
        .all()
    )
    return [_to_out(r, None, 0) for r in replies]


# ---------- Authenticated writes ----------


@router.post("/verses/{verse_id}/comments", response_model=CommentOut, status_code=201)
def create_comment(
    verse_id: int,
    payload: CommentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    verse = db.get(Verse, verse_id)
    if not verse:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    if payload.parent_id is not None:
        parent = db.get(VerseComment, payload.parent_id)
        if not parent or parent.verse_id != verse_id:
            raise _err(400, "የወላጅ አስተያየት ልክ አይደለም", "Invalid parent comment")
        # Only one level of replies
        if parent.parent_id is not None:
            raise _err(400, "ለምላሽ ምላሽ መስጠት አይቻልም", "Cannot reply to a reply")

    c = VerseComment(
        user_id=current.id,
        verse_id=verse_id,
        parent_id=payload.parent_id,
        content_am=payload.content_am,
    )
    db.add(c)
    db.flush()
    record(
        db,
        user=current,
        action="create",
        entity="verse_comment",
        entity_id=c.id,
        before=None,
        after={"verse_id": verse_id, "parent_id": payload.parent_id},
        request=request,
    )
    db.commit()
    db.refresh(c)
    return _to_out(c, current)


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def update_comment(
    comment_id: int,
    payload: CommentUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    c = db.get(VerseComment, comment_id)
    if not c:
        raise _err(404, "አስተያየቱ አልተገኘም", "Comment not found")
    if c.user_id != current.id and current.role != "admin":
        raise _err(403, "ይህን ማሻሻል አይችሉም", "Not allowed")
    c.content_am = payload.content_am
    db.commit()
    db.refresh(c)
    return _to_out(c, current)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    c = db.get(VerseComment, comment_id)
    if not c:
        raise _err(404, "አስተያየቱ አልተገኘም", "Comment not found")
    if c.user_id != current.id and current.role != "admin":
        raise _err(403, "ይህን መሰረዝ አይችሉም", "Not allowed")
    db.delete(c)
    db.commit()
    return None


# ---------- Admin moderation ----------


@router.get(
    "/moderation/comments",
    response_model=PageResponse[CommentAdminOut],
    dependencies=[Depends(require_admin)],
)
def list_comments_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    only_hidden: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Moderation queue — admin only."""
    q = db.query(VerseComment)
    if only_hidden:
        q = q.filter(VerseComment.is_hidden.is_(True))
    total = q.count()
    items = (
        q.order_by(VerseComment.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    out = []
    for c in items:
        base = _to_out(c, None, 0)
        out.append(CommentAdminOut(**base.model_dump()))
    return PageResponse[CommentAdminOut](
        data=out,
        meta=paginate(page, per_page, total),
    )


@router.post(
    "/moderation/comments/{comment_id}/hide",
    response_model=CommentAdminOut,
    dependencies=[Depends(require_admin)],
)
def hide_comment(
    comment_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    c = db.get(VerseComment, comment_id)
    if not c:
        raise _err(404, "አስተያየቱ አልተገኘም", "Comment not found")
    c.is_hidden = True
    record(
        db,
        user=None,
        action="update",
        entity="verse_comment",
        entity_id=c.id,
        before={"is_hidden": False},
        after={"is_hidden": True},
        request=request,
    )
    db.commit()
    db.refresh(c)
    return CommentAdminOut(**_to_out(c, None, 0).model_dump())


@router.post(
    "/moderation/comments/{comment_id}/unhide",
    response_model=CommentAdminOut,
    dependencies=[Depends(require_admin)],
)
def unhide_comment(
    comment_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    c = db.get(VerseComment, comment_id)
    if not c:
        raise _err(404, "አስተያየቱ አልተገኘም", "Comment not found")
    c.is_hidden = False
    record(
        db,
        user=None,
        action="update",
        entity="verse_comment",
        entity_id=c.id,
        before={"is_hidden": True},
        after={"is_hidden": False},
        request=request,
    )
    db.commit()
    db.refresh(c)
    return CommentAdminOut(**_to_out(c, None, 0).model_dump())
