from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.audio import ChapterAudio
from app.models.bible import Book, Translation
from app.schemas.audio import ChapterAudioOut
from app.utils.book_resolver import resolve_book

router = APIRouter(prefix="/audio", tags=["Audio"])


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error_am": am, "error_en": en},
    )


@router.get(
    "/{book}/{chapter}",
    response_model=ChapterAudioOut | None,
    summary="Audio for a chapter (if available)",
)
def get_chapter_audio(
    book: str,
    chapter: int,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """
    Return the published audio recording for a chapter, or null if
    none exists yet. Callers should treat null as "no audio available".
    """
    b = resolve_book(db, book)
    if not b:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")

    t = db.query(Translation).filter_by(code=translation).first()
    if not t:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    audio = (
        db.query(ChapterAudio)
        .filter_by(
            translation_id=t.id,
            book_id=b.id,
            chapter=chapter,
            is_published=True,
        )
        .order_by(ChapterAudio.id)
        .first()
    )

    if not audio:
        return None

    return ChapterAudioOut(**audio.to_dict())


@router.get(
    "/books/{slug}/chapters-with-audio",
    response_model=list[int],
    summary="List chapter numbers that have audio for a book",
)
def chapters_with_audio(
    slug: str,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """
    Return the list of chapter numbers in a book that have published audio.
    Used by the reader to show a small indicator on chapters that are listenable.
    """
    b = resolve_book(db, slug)
    if not b:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {slug}")

    t = db.query(Translation).filter_by(code=translation).first()
    if not t:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    rows = (
        db.query(ChapterAudio.chapter)
        .filter_by(
            translation_id=t.id,
            book_id=b.id,
            is_published=True,
        )
        .distinct()
        .order_by(ChapterAudio.chapter)
        .all()
    )

    return [r.chapter for r in rows]