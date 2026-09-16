from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, distinct
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db

from app.models.user import User, Bookmark
from app.models.bible import Book, Verse
from app.models.user_content import VerseNote, Highlight, ReadingHistory
from app.schemas.user import BookmarkCreate, BookmarkOut
from app.schemas.user_content import (
    NoteCreate,
    NoteUpdate,
    NoteOut,
    HighlightCreate,
    HighlightOut,
    HistoryPing,
    HistoryOut,
    UserStats,
)
from app.schemas.envelope import PageResponse, paginate
from app.utils.book_resolver import resolve_book

router = APIRouter(prefix="/users", tags=["Users"])


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error_am": am, "error_en": en},
    )


# ============================================================
# Output helpers — embed the verse reference so the frontend
# doesn't have to fetch it separately for each row.
# ============================================================


def _bookmark_out(b: Bookmark) -> dict:
    v = b.verse
    return {
        "id": b.id,
        "verse_id": b.verse_id,
        "note_am": b.note_am,
        "created_at": b.created_at,
        "book_slug": v.book.slug if v and v.book else None,
        "book_name_am": v.book.name_am if v and v.book else None,
        "chapter": v.chapter if v else None,
        "verse_number": v.verse_number if v else None,
        "text_am": v.text_am if v else None,
    }


def _note_out(n: VerseNote) -> dict:
    v = n.verse
    return {
        "id": n.id,
        "verse_id": n.verse_id,
        "content_am": n.content_am,
        "color": n.color,
        "created_at": n.created_at,
        "updated_at": n.updated_at,
        "book_slug": v.book.slug if v and v.book else None,
        "book_name_am": v.book.name_am if v and v.book else None,
        "chapter": v.chapter if v else None,
        "verse_number": v.verse_number if v else None,
        "text_am": v.text_am if v else None,
    }


def _highlight_out(h: Highlight) -> HighlightOut:
    return HighlightOut(
        id=h.id,
        book_id=h.book_id,
        book_slug=h.book.slug if h.book else None,
        book_name_am=h.book.name_am if h.book else None,
        chapter=h.chapter,
        start_verse=h.start_verse,
        end_verse=h.end_verse,
        color=h.color,
        created_at=h.created_at,
    )


def _history_out(h: ReadingHistory) -> HistoryOut:
    return HistoryOut(
        id=h.id,
        book_id=h.book_id,
        book_slug=h.book.slug if h.book else None,
        book_name_am=h.book.name_am if h.book else None,
        chapter=h.chapter,
        first_seen_at=h.first_seen_at,
        last_seen_at=h.last_seen_at,
        visit_count=h.visit_count,
    )


# ============================================================
# BOOKMARKS
# ============================================================


@router.get("/me/bookmarks", response_model=PageResponse[BookmarkOut])
def list_bookmarks(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Paginated bookmarks for the current user, with embedded verse refs."""
    q = db.query(Bookmark).filter(Bookmark.user_id == current.id)
    total = q.count()
    items = (
        q.order_by(Bookmark.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[BookmarkOut](
        data=[BookmarkOut.model_validate(_bookmark_out(b)) for b in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/me/bookmarks/{bookmark_id}", response_model=BookmarkOut)
def get_bookmark(
    bookmark_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = db.query(Bookmark).filter_by(id=bookmark_id, user_id=current.id).first()
    if not bm:
        raise _err(404, "ምልክቱ አልተገኘም", "Bookmark not found")
    return BookmarkOut.model_validate(_bookmark_out(bm))


@router.post("/me/bookmarks", response_model=BookmarkOut, status_code=201)
def create_bookmark(
    payload: BookmarkCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verse = db.get(Verse, payload.verse_id)
    if not verse:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    existing = (
        db.query(Bookmark)
        .filter_by(user_id=current.id, verse_id=payload.verse_id)
        .first()
    )
    if existing:
        raise _err(409, "ጥቅሱ አስቀድሞ ተመልክቷል", "Already bookmarked")

    bm = Bookmark(
        user_id=current.id, verse_id=payload.verse_id, note_am=payload.note_am
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return BookmarkOut.model_validate(_bookmark_out(bm))


@router.patch("/me/bookmarks/{bookmark_id}", response_model=BookmarkOut)
def update_bookmark(
    bookmark_id: int,
    payload: dict,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = db.query(Bookmark).filter_by(id=bookmark_id, user_id=current.id).first()
    if not bm:
        raise _err(404, "ምልክቱ አልተገኘም", "Bookmark not found")
    if "note_am" in payload:
        bm.note_am = payload["note_am"]
    db.commit()
    db.refresh(bm)
    return BookmarkOut.model_validate(_bookmark_out(bm))


@router.delete("/me/bookmarks/{bookmark_id}", status_code=204)
def delete_bookmark(
    bookmark_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = db.query(Bookmark).filter_by(id=bookmark_id, user_id=current.id).first()
    if not bm:
        raise _err(404, "ምልክቱ አልተገኘም", "Bookmark not found")
    db.delete(bm)
    db.commit()
    return None


# ============================================================
# NOTES
# ============================================================


@router.get("/me/notes", response_model=PageResponse[NoteOut])
def list_notes(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    verse_id: int | None = Query(None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Paginated notes for the current user, with embedded verse refs."""
    q = db.query(VerseNote).filter(VerseNote.user_id == current.id)
    if verse_id is not None:
        q = q.filter(VerseNote.verse_id == verse_id)
    total = q.count()
    items = (
        q.order_by(VerseNote.updated_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[NoteOut](
        data=[NoteOut.model_validate(_note_out(n)) for n in items],
        meta=paginate(page, per_page, total),
    )


@router.post("/me/notes", response_model=NoteOut, status_code=201)
def create_note(
    payload: NoteCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verse = db.get(Verse, payload.verse_id)
    if not verse:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    note = VerseNote(
        user_id=current.id,
        verse_id=payload.verse_id,
        content_am=payload.content_am,
        color=payload.color,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return NoteOut.model_validate(_note_out(note))


@router.patch("/me/notes/{note_id}", response_model=NoteOut)
def update_note(
    note_id: int,
    payload: NoteUpdate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(VerseNote).filter_by(id=note_id, user_id=current.id).first()
    if not note:
        raise _err(404, "ማስታወሻው አልተገኘም", "Note not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(note, k, v)
    db.commit()
    db.refresh(note)
    return NoteOut.model_validate(_note_out(note))


@router.delete("/me/notes/{note_id}", status_code=204)
def delete_note(
    note_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(VerseNote).filter_by(id=note_id, user_id=current.id).first()
    if not note:
        raise _err(404, "ማስታወሻው አልተገኘም", "Note not found")
    db.delete(note)
    db.commit()
    return None


# ============================================================
# HIGHLIGHTS
# ============================================================


@router.get("/me/highlights", response_model=PageResponse[HighlightOut])
def list_highlights(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    book_slug: str | None = Query(None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Highlight).filter(Highlight.user_id == current.id)
    if book_slug:
        book = resolve_book(db, book_slug)
        if not book:
            raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book_slug}")
        q = q.filter(Highlight.book_id == book.id)
    total = q.count()
    items = (
        q.order_by(Highlight.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[HighlightOut](
        data=[_highlight_out(h) for h in items],
        meta=paginate(page, per_page, total),
    )


@router.post("/me/highlights", response_model=HighlightOut, status_code=201)
def create_highlight(
    payload: HighlightCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create or update a highlight at the given coordinates."""
    book = resolve_book(db, payload.book_slug)
    if not book:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {payload.book_slug}")

    if payload.end_verse < payload.start_verse:
        raise _err(
            400,
            "የመጨረሻው ጥቅስ ከመጀመሪያው በፊት መሆን አይችልም",
            "end_verse must be >= start_verse",
        )

    # Upsert: if a highlight already exists at these coordinates, update
    # its color instead of creating a duplicate row.
    existing = (
        db.query(Highlight)
        .filter_by(
            user_id=current.id,
            book_id=book.id,
            chapter=payload.chapter,
            start_verse=payload.start_verse,
            end_verse=payload.end_verse,
        )
        .first()
    )

    if existing:
        existing.color = payload.color
        db.commit()
        db.refresh(existing)
        return _highlight_out(existing)

    h = Highlight(
        user_id=current.id,
        book_id=book.id,
        chapter=payload.chapter,
        start_verse=payload.start_verse,
        end_verse=payload.end_verse,
        color=payload.color,
    )
    db.add(h)
    db.commit()
    db.refresh(h)
    return _highlight_out(h)


@router.delete("/me/highlights/{highlight_id}", status_code=204)
def delete_highlight(
    highlight_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a highlight. Returns 204 on success, 404 if not found."""
    h = db.query(Highlight).filter_by(id=highlight_id, user_id=current.id).first()
    if not h:
        raise _err(
            404,
            "አድማሚው አልተገኘም",
            "Highlight not found",
        )
    db.delete(h)
    db.commit()
    return None


# ============================================================
# READING HISTORY
# ============================================================


@router.post("/me/history", response_model=HistoryOut)
def ping_history(
    payload: HistoryPing,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Record that the user opened a chapter. Idempotent-ish:
    updates last_seen_at and increments visit_count on repeat visits.
    """
    book = resolve_book(db, payload.book_slug)
    if not book:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {payload.book_slug}")
    if payload.chapter < 1 or payload.chapter > book.total_chapters:
        raise _err(400, "ምዕራፉ ከሚፈቀደው ክልል ውጪ ነው", "Chapter out of range")

    row = (
        db.query(ReadingHistory)
        .filter_by(user_id=current.id, book_id=book.id, chapter=payload.chapter)
        .first()
    )
    if row:
        row.visit_count += 1
        row.last_seen_at = datetime.utcnow()
    else:
        row = ReadingHistory(
            user_id=current.id,
            book_id=book.id,
            chapter=payload.chapter,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return _history_out(row)


@router.get("/me/history", response_model=PageResponse[HistoryOut])
def list_history(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ReadingHistory).filter(ReadingHistory.user_id == current.id)
    total = q.count()
    items = (
        q.order_by(ReadingHistory.last_seen_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[HistoryOut](
        data=[_history_out(h) for h in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/me/history/continue", response_model=HistoryOut | None)
def continue_reading(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Most recent chapter the user touched — for 'Continue reading'."""
    row = (
        db.query(ReadingHistory)
        .filter(ReadingHistory.user_id == current.id)
        .order_by(ReadingHistory.last_seen_at.desc())
        .first()
    )
    return _history_out(row) if row else None


# ============================================================
# STATS
# ============================================================


def _compute_streaks(rows: list[ReadingHistory]) -> tuple[int, int]:
    """
    Returns (current_streak_days, longest_streak_days).
    A streak = consecutive calendar days on which the user read.
    """
    if not rows:
        return (0, 0)
    days = sorted({r.last_seen_at.date() for r in rows})

    longest = 1
    current_run = 1
    for i in range(1, len(days)):
        if (days[i] - days[i - 1]).days == 1:
            current_run += 1
            longest = max(longest, current_run)
        else:
            current_run = 1

    today = date.today()
    current = 0
    if days[-1] == today or days[-1] == today - timedelta(days=1):
        current = 1
        for i in range(len(days) - 1, 0, -1):
            if (days[i] - days[i - 1]).days == 1:
                current += 1
            else:
                break
    return (current, longest)


@router.get("/me/stats", response_model=UserStats)
def get_stats(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Dashboard-style stats for the current user."""
    bookmarks = db.query(Bookmark).filter_by(user_id=current.id).count()
    notes = db.query(VerseNote).filter_by(user_id=current.id).count()
    highlights = db.query(Highlight).filter_by(user_id=current.id).count()

    rows = db.query(ReadingHistory).filter_by(user_id=current.id).all()
    chapters_read = len(rows)
    distinct_books = (
        db.query(func.count(distinct(ReadingHistory.book_id)))
        .filter(ReadingHistory.user_id == current.id)
        .scalar()
    ) or 0

    current_streak, longest_streak = _compute_streaks(rows)

    return UserStats(
        bookmarks=bookmarks,
        notes=notes,
        highlights=highlights,
        chapters_read=chapters_read,
        distinct_books_read=distinct_books,
        current_streak_days=current_streak,
        longest_streak_days=longest_streak,
    )
