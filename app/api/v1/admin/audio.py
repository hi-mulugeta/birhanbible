from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.audio import ChapterAudio
from app.models.bible import Book, Translation
from app.schemas.audio import (
    ChapterAudioCreate,
    ChapterAudioUpdate,
    ChapterAudioOut,
)
from app.schemas.admin import DeleteResult
from app.schemas.envelope import PageResponse, paginate
from app.core.deps import require_contributor
from app.utils.book_resolver import resolve_book
from app.api.v1.admin._helpers import err, get_or_404
from app.services.audit import record

router = APIRouter(prefix="/audio", tags=["Admin · Audio"])


# Route ordering: all literal routes first, dynamic last.


@router.get(
    "",
    response_model=PageResponse[ChapterAudioOut],
    dependencies=[Depends(require_contributor)],
)
def list_audio_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    book_slug: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all chapter audio."""
    q = db.query(ChapterAudio)
    if book_slug:
        book = resolve_book(db, book_slug)
        if not book:
            raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book_slug}")
        q = q.filter(ChapterAudio.book_id == book.id)

    total = q.count()
    items = (
        q.order_by(ChapterAudio.book_id, ChapterAudio.chapter)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return PageResponse[ChapterAudioOut](
        data=[ChapterAudioOut(**a.to_dict()) for a in items],
        meta=paginate(page, per_page, total),
    )


@router.post(
    "",
    response_model=ChapterAudioOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_audio(
    payload: ChapterAudioCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """Create a new chapter audio record."""
    book = resolve_book(db, payload.book_slug)
    if not book:
        raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {payload.book_slug}")

    if payload.chapter < 1 or payload.chapter > book.total_chapters:
        raise err(400, "ምዕራፉ ከሚፈቀደው ክልል ውጪ ነው", "Chapter out of range")

    if payload.start_verse is not None and payload.end_verse is not None:
        if payload.end_verse < payload.start_verse:
            raise err(
                400,
                "የመጨረሻው ጥቅስ ከመጀመሪያው በፊት መሆን አይችልም",
                "end_verse must be >= start_verse",
            )

    trans = db.query(Translation).filter_by(code=payload.translation_code).first()
    if not trans:
        raise err(
            404, "ትርጉሙ አልተገኘም", f"Translation not found: {payload.translation_code}"
        )

    # Prevent duplicates at the same scope
    existing = (
        db.query(ChapterAudio)
        .filter_by(
            translation_id=trans.id,
            book_id=book.id,
            chapter=payload.chapter,
            start_verse=payload.start_verse,
            end_verse=payload.end_verse,
        )
        .first()
    )
    if existing:
        raise err(
            409,
            "ለዚህ ምዕራፍ ድምጽ አስቀድሞ ተመዝግቧል",
            "Audio already exists for this chapter scope",
        )

    audio = ChapterAudio(
        translation_id=trans.id,
        book_id=book.id,
        chapter=payload.chapter,
        start_verse=payload.start_verse,
        end_verse=payload.end_verse,
        url=payload.url,
        format=payload.format,
        duration_seconds=payload.duration_seconds,
        file_size_bytes=payload.file_size_bytes,
        reciter_name_am=payload.reciter_name_am,
        reciter_name_en=payload.reciter_name_en,
        source_am=payload.source_am,
        notes_am=payload.notes_am,
        is_published=payload.is_published,
    )
    db.add(audio)
    db.flush()

    record(
        db,
        user=None,
        action="create",
        entity="chapter_audio",
        entity_id=audio.id,
        before=None,
        after={"book": book.slug, "chapter": audio.chapter, "url": audio.url},
        request=request,
    )

    db.commit()
    db.refresh(audio)
    return ChapterAudioOut(**audio.to_dict())


@router.patch(
    "/{audio_id}",
    response_model=ChapterAudioOut,
    dependencies=[Depends(require_contributor)],
)
def update_audio(
    audio_id: int,
    payload: ChapterAudioUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    audio = get_or_404(
        db,
        ChapterAudio,
        audio_id,
        "ድምጹ አልተገኘም",
        "Audio not found",
    )

    before = audio.to_dict()
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(audio, k, v)

    record(
        db,
        user=None,
        action="update",
        entity="chapter_audio",
        entity_id=audio.id,
        before=before,
        after=audio.to_dict(),
        request=request,
    )

    db.commit()
    db.refresh(audio)
    return ChapterAudioOut(**audio.to_dict())


@router.delete(
    "/{audio_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_audio(
    audio_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    audio = get_or_404(
        db,
        ChapterAudio,
        audio_id,
        "ድምጹ አልተገኘም",
        "Audio not found",
    )
    before = audio.to_dict()
    db.delete(audio)
    record(
        db,
        user=None,
        action="delete",
        entity="chapter_audio",
        entity_id=audio_id,
        before=before,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=audio_id)
