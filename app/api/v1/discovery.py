from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, distinct
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.models.commentary import Commentary
from app.models.discovery import (
    CrossReference,
    Topic,
    TopicVerse,
    Tag,
    VerseTag,
)
from app.schemas.discovery import (
    CrossReferenceOut,
    TopicOut,
    TopicVerseOut,
    TagOut,
    VerseTagOut,
)
from app.core.deps import require_contributor
from app.schemas.envelope import PageResponse, paginate
from app.utils.book_resolver import resolve_book
from app.utils.amharic import to_ethiopic_numeral

router = APIRouter(tags=["Discovery"])


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error_am": am, "error_en": en})


# ============================================================
# CROSS-REFERENCES
# ============================================================


@router.get(
    "/cross-references",
    response_model=PageResponse[dict],
    dependencies=[Depends(require_contributor)],
)
def list_cross_references_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=200),
    relation: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all cross-references."""
    q = db.query(CrossReference)
    if relation:
        q = q.filter(CrossReference.relation == relation)

    total = q.count()
    items = (
        q.order_by(CrossReference.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    data = []
    for r in items:
        source = db.get(Verse, r.source_verse_id)
        target = db.get(Verse, r.target_verse_id)
        data.append(
            {
                "id": r.id,
                "source_verse_id": r.source_verse_id,
                "target_verse_id": r.target_verse_id,
                "source_ref": _verse_ref(source),
                "target_ref": _verse_ref(target),
                "relation": r.relation,
                "weight": r.weight,
                "note_am": r.note_am,
            }
        )

    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )


@router.get(
    "/bible/{book}/{chapter}/{verse}/related", response_model=list[CrossReferenceOut]
)
def get_related_verses(
    book: str,
    chapter: int,
    verse: int,
    translation: str = Query("AMH1954"),
    relation: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """Cross-references FROM this verse TO other verses."""
    b = resolve_book(db, book)
    if not b:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")
    t = db.query(Translation).filter_by(code=translation).first()
    if not t:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    v = (
        db.query(Verse)
        .filter_by(
            book_id=b.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=t.id,
        )
        .first()
    )
    if not v:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    q = db.query(CrossReference).filter(CrossReference.source_verse_id == v.id)
    if relation:
        q = q.filter(CrossReference.relation == relation)

    rows = q.order_by(CrossReference.weight.desc()).all()

    out = []
    for ref in rows:
        tv = db.get(Verse, ref.target_verse_id)
        if not tv:
            continue
        out.append(
            CrossReferenceOut(
                id=ref.id,
                target_verse_id=tv.id,
                book_slug=tv.book.slug if tv.book else None,
                book_name_am=tv.book.name_am if tv.book else None,
                chapter=tv.chapter,
                verse_number=tv.verse_number,
                text_am=tv.text_am,
                relation=ref.relation,
                weight=ref.weight,
                note_am=ref.note_am,
            )
        )
    return out


@router.get(
    "/bible/{book}/{chapter}/{verse}/parallel", response_model=list[CrossReferenceOut]
)
def get_parallel_verses(
    book: str,
    chapter: int,
    verse: int,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Synoptic parallels — convenience wrapper around ?relation=parallel."""
    return get_related_verses(
        book, chapter, verse, translation, relation="parallel", db=db
    )


# ============================================================
# TOPICS
# ============================================================


@router.get("/topics", response_model=PageResponse[TopicOut])
def list_topics(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    q: str | None = Query(None, description="Search by Amharic or English name"),
    db: Session = Depends(get_db),
):
    query = db.query(Topic)
    if q:
        like = f"%{q}%"
        query = query.filter((Topic.name_am.ilike(like)) | (Topic.name_en.ilike(like)))
    total = query.count()
    items = (
        query.order_by(Topic.name_am)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[TopicOut](
        data=[TopicOut.model_validate(t) for t in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/topics/{slug}", response_model=TopicOut)
def get_topic(slug: str, db: Session = Depends(get_db)):
    t = db.query(Topic).filter_by(slug=slug).first()
    if not t:
        raise _err(404, "ርዕሱ አልተገኘም", f"Topic not found: {slug}")
    return t


@router.get("/bible/{book}/{chapter}/{verse}/topics", response_model=list[TopicOut])
def get_verse_topics(
    book: str,
    chapter: int,
    verse: int,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Topics this verse belongs to (via the topic_verses join table)."""
    b = resolve_book(db, book)
    if not b:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")

    t = db.query(Translation).filter_by(code=translation).first()
    if not t:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    v = (
        db.query(Verse)
        .filter_by(
            book_id=b.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=t.id,
        )
        .first()
    )
    if not v:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    rows = (
        db.query(Topic)
        .join(TopicVerse, TopicVerse.topic_id == Topic.id)
        .filter(TopicVerse.verse_id == v.id)
        .order_by(TopicVerse.rank.desc(), Topic.name_am)
        .all()
    )
    return [TopicOut.model_validate(topic) for topic in rows]


@router.get("/topics/{slug}/verses", response_model=PageResponse[TopicVerseOut])
def get_topic_verses(
    slug: str,
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=200),
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    t = db.query(Topic).filter_by(slug=slug).first()
    if not t:
        raise _err(404, "ርዕሱ አልተገኘም", f"Topic not found: {slug}")

    tr = db.query(Translation).filter_by(code=translation).first()
    if not tr:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    q = (
        db.query(TopicVerse)
        .join(Verse, TopicVerse.verse_id == Verse.id)
        .filter(TopicVerse.topic_id == t.id, Verse.translation_id == tr.id)
    )
    total = q.count()
    rows = (
        q.order_by(TopicVerse.rank.desc(), TopicVerse.verse_id)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    data = []
    for tv in rows:
        v = db.get(Verse, tv.verse_id)
        ref = _verse_ref(v)
        if not ref:
            continue
        data.append(TopicVerseOut(rank=tv.rank, **ref))

    return PageResponse[TopicVerseOut](
        data=data,
        meta=paginate(page, per_page, total),
    )


# ============================================================
# TAGS
# ============================================================


@router.get("/tags", response_model=PageResponse[TagOut])
def list_tags(
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(Tag)
    total = q.count()
    items = q.order_by(Tag.name_am).offset((page - 1) * per_page).limit(per_page).all()
    return PageResponse[TagOut](
        data=[TagOut.model_validate(t) for t in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/tags/{slug}", response_model=TagOut)
def get_tag(slug: str, db: Session = Depends(get_db)):
    t = db.query(Tag).filter_by(slug=slug).first()
    if not t:
        raise _err(404, "መለያው አልተገኘም", f"Tag not found: {slug}")
    return t


@router.get("/tags/{slug}/verses", response_model=PageResponse[dict])
def get_tag_verses(
    slug: str,
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=200),
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    t = db.query(Tag).filter_by(slug=slug).first()
    if not t:
        raise _err(404, "መለያው አልተገኘም", f"Tag not found: {slug}")
    tr = db.query(Translation).filter_by(code=translation).first()
    if not tr:
        raise _err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    q = (
        db.query(VerseTag)
        .join(Verse, VerseTag.verse_id == Verse.id)
        .filter(VerseTag.tag_id == t.id, Verse.translation_id == tr.id)
    )
    total = q.count()
    rows = (
        q.order_by(VerseTag.verse_id)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    data = [_verse_ref(r.verse) for r in rows]
    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )


@router.get("/bible/{book}/{chapter}/{verse}/tags", response_model=list[TagOut])
def get_verse_tags(
    book: str,
    chapter: int,
    verse: int,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    b = resolve_book(db, book)
    if not b:
        raise _err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")
    t = db.query(Translation).filter_by(code=translation).first()
    if not t:
        raise _err(404, "ትርጉሙ አልተገኘም", "Translation not found")

    v = (
        db.query(Verse)
        .filter_by(
            book_id=b.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=t.id,
        )
        .first()
    )
    if not v:
        raise _err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    rows = (
        db.query(Tag)
        .join(VerseTag, VerseTag.tag_id == Tag.id)
        .filter(VerseTag.verse_id == v.id)
        .order_by(Tag.name_am)
        .all()
    )
    return [TagOut.model_validate(t) for t in rows]


def _verse_ref(v: Verse | None) -> dict | None:
    if not v:
        return None
    return {
        "verse_id": v.id,
        "book_slug": v.book.slug if v.book else None,
        "book_name_am": v.book.name_am if v.book else None,
        "chapter": v.chapter,
        "verse_number": v.verse_number,
        "text_am": v.text_am,
    }
