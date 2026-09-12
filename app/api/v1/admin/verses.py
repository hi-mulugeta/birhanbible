from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.schemas.bible import VerseOut
from app.schemas.admin import VerseCreate, VerseBulkCreate, VerseUpdate, DeleteResult
from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404
from app.utils.amharic import normalize_amharic, to_ethiopic_numeral

router = APIRouter(prefix="/verses", tags=["Admin · Verses"])


def _verse_out(v: Verse) -> dict:
    return {
        "id": v.id,
        "book": v.book.slug if v.book else None,
        "book_name_am": v.book.name_am if v.book else None,
        "chapter": v.chapter,
        "verse_number": v.verse_number,
        "text_am": v.text_am,
        "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
        "commentary_count": len(v.commentaries),
    }


def _resolve_book(db: Session, slug: str) -> Book:
    book = db.query(Book).filter_by(slug=slug).first()
    if not book:
        raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {slug}")
    return book


def _resolve_translation(db: Session, code: str) -> Translation:
    t = db.query(Translation).filter_by(code=code).first()
    if not t:
        raise err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {code}")
    return t


@router.post(
    "",
    response_model=VerseOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_verse(payload: VerseCreate, db: Session = Depends(get_db)):
    """Create a single verse. Contributor or admin."""
    book = _resolve_book(db, payload.book_slug)
    trans = _resolve_translation(db, payload.translation_code)

    existing = (
        db.query(Verse)
        .filter_by(
            translation_id=trans.id,
            book_id=book.id,
            chapter=payload.chapter,
            verse_number=payload.verse_number,
        )
        .first()
    )
    if existing:
        raise err(
            409,
            "ይህ ጥቅስ አስቀድሞ አለ",
            f"Verse already exists: {payload.book_slug} {payload.chapter}:{payload.verse_number}",
        )

    v = Verse(
        translation_id=trans.id,
        book_id=book.id,
        chapter=payload.chapter,
        verse_number=payload.verse_number,
        text_am=payload.text_am,
        text_plain=normalize_amharic(payload.text_am),
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return _verse_out(v)


@router.post(
    "/bulk",
    response_model=dict,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_verses_bulk(payload: VerseBulkCreate, db: Session = Depends(get_db)):
    """
    Bulk-create verses for a chapter. Contributor or admin.
    Skips existing verses (idempotent).
    """
    book = _resolve_book(db, payload.book_slug)
    trans = _resolve_translation(db, payload.translation_code)

    created = 0
    skipped = 0
    for item in payload.verses:
        num = item.get("verse")
        text = item.get("text")
        if not num or not text:
            skipped += 1
            continue

        exists = (
            db.query(Verse)
            .filter_by(
                translation_id=trans.id,
                book_id=book.id,
                chapter=payload.chapter,
                verse_number=num,
            )
            .first()
        )
        if exists:
            skipped += 1
            continue

        db.add(
            Verse(
                translation_id=trans.id,
                book_id=book.id,
                chapter=payload.chapter,
                verse_number=num,
                text_am=text,
                text_plain=normalize_amharic(text),
            )
        )
        created += 1

    db.commit()
    return {
        "created": created,
        "skipped": skipped,
        "book": book.slug,
        "chapter": payload.chapter,
        "translation": trans.code,
    }


@router.patch(
    "/{verse_id}", response_model=VerseOut, dependencies=[Depends(require_contributor)]
)
def update_verse(verse_id: int, payload: VerseUpdate, db: Session = Depends(get_db)):
    """Update verse text. Contributor or admin."""
    v = get_or_404(db, Verse, verse_id, "ጥቅሱ አልተገኘም", "Verse not found")
    data = payload.model_dump(exclude_unset=True)
    if "text_am" in data:
        v.text_am = data["text_am"]
        v.text_plain = normalize_amharic(data["text_am"])
    db.commit()
    db.refresh(v)
    return _verse_out(v)


@router.delete(
    "/{verse_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_verse(verse_id: int, db: Session = Depends(get_db)):
    """Delete a verse. Contributor or admin. Cascades commentaries."""
    v = get_or_404(db, Verse, verse_id, "ጥቅሱ አልተገኘም", "Verse not found")
    db.delete(v)
    db.commit()
    return DeleteResult(deleted=True, id=verse_id)
