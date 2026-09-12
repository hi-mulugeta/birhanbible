from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.user import User, Bookmark
from app.models.bible import Verse
from app.schemas.user import BookmarkCreate, BookmarkOut
from app.core.deps import get_current_user

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me/bookmarks", response_model=dict)
def list_bookmarks(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Bookmark).filter(Bookmark.user_id == current.id)
    total = q.count()
    items = (
        q.order_by(Bookmark.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    pages = (total + per_page - 1) // per_page if per_page else 1
    return {
        "bookmarks": [BookmarkOut.model_validate(b) for b in items],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": pages,
        },
    }


@router.post("/me/bookmarks", response_model=BookmarkOut, status_code=201)
def create_bookmark(
    payload: BookmarkCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verse = db.get(Verse, payload.verse_id)
    if not verse:
        raise HTTPException(
            404, detail={"error_am": "ጥቅሱ አልተገኘም", "error_en": "Verse not found"}
        )
    existing = (
        db.query(Bookmark)
        .filter_by(user_id=current.id, verse_id=payload.verse_id)
        .first()
    )
    if existing:
        raise HTTPException(
            409,
            detail={"error_am": "ጥቅሱ አስቀድሞ ተመልክቷል", "error_en": "Already bookmarked"},
        )
    bm = Bookmark(
        user_id=current.id, verse_id=payload.verse_id, note_am=payload.note_am
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return bm


@router.delete("/me/bookmarks/{bookmark_id}", status_code=204)
def delete_bookmark(
    bookmark_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = db.query(Bookmark).filter_by(id=bookmark_id, user_id=current.id).first()
    if not bm:
        raise HTTPException(
            404, detail={"error_am": "ምልክቱ አልተገኘም", "error_en": "Bookmark not found"}
        )
    db.delete(bm)
    db.commit()
    return None
