from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Verse, Translation, Book
from app.models.discovery import (
    CrossReference,
    Topic,
    TopicVerse,
    Tag,
    VerseTag,
)
from app.schemas.admin import DeleteResult
from app.schemas.discovery import (
    CrossReferenceCreate,
    TopicCreate,
    TopicUpdate,
    TopicAttach,
    TagCreate,
    VerseTagAttach,
    TagOut,
)
from app.schemas.envelope import PageResponse, paginate
from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check
from app.services.audit import record

router = APIRouter(prefix="/discovery", tags=["Admin · Discovery"])


# ---------- Cross-references ----------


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


@router.post(
    "/cross-references", status_code=201, dependencies=[Depends(require_contributor)]
)
def create_cross_reference(
    payload: CrossReferenceCreate, request: Request, db: Session = Depends(get_db)
):
    if not db.get(Verse, payload.source_verse_id):
        raise err(404, "የመነሻ ጥቅሱ አልተገኘም", "Source verse not found")
    if not db.get(Verse, payload.target_verse_id):
        raise err(404, "የመድረሻ ጥቅሱ አልተገኘም", "Target verse not found")
    if payload.source_verse_id == payload.target_verse_id:
        raise err(400, "ከራሱ ጋር መገናኘት አይቻልም", "Cannot reference self")

    existing = (
        db.query(CrossReference)
        .filter_by(
            source_verse_id=payload.source_verse_id,
            target_verse_id=payload.target_verse_id,
            relation=payload.relation,
        )
        .first()
    )
    if existing:
        raise err(409, "ይህ ግንኙነት አስቀድሞ አለ", "Cross-reference already exists")

    r = CrossReference(**payload.model_dump())
    db.add(r)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="cross_reference",
        entity_id=r.id,
        before=None,
        after=payload.model_dump(),
        request=request,
    )
    db.commit()
    return {"id": r.id, "created": True}


@router.delete(
    "/cross-references/{ref_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_cross_reference(
    ref_id: int, request: Request, db: Session = Depends(get_db)
):
    r = get_or_404(
        db, CrossReference, ref_id, "ግንኙነቱ አልተገኘም", "Cross-reference not found"
    )
    db.delete(r)
    record(
        db,
        user=None,
        action="delete",
        entity="cross_reference",
        entity_id=ref_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=ref_id)


# ---------- Topics ----------


@router.post("/topics", status_code=201, dependencies=[Depends(require_contributor)])
def create_topic(payload: TopicCreate, request: Request, db: Session = Depends(get_db)):
    duplicate_check(
        db,
        Topic,
        "slug",
        payload.slug,
        "ይህ slug አስቀድሞ አለ",
        f"Topic slug '{payload.slug}' already exists",
    )
    t = Topic(**payload.model_dump())
    db.add(t)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="topic",
        entity_id=t.id,
        before=None,
        after=payload.model_dump(),
        request=request,
    )
    db.commit()
    return {"id": t.id, "slug": t.slug}


@router.patch("/topics/{topic_id}", dependencies=[Depends(require_contributor)])
def update_topic(
    topic_id: int, payload: TopicUpdate, request: Request, db: Session = Depends(get_db)
):
    t = get_or_404(db, Topic, topic_id, "ርዕሱ አልተገኘም", "Topic not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="topic",
        entity_id=t.id,
        before=None,
        after=payload.model_dump(),
        request=request,
    )
    db.commit()
    return {"id": t.id, "updated": True}


@router.delete(
    "/topics/{topic_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_topic(topic_id: int, request: Request, db: Session = Depends(get_db)):
    t = get_or_404(db, Topic, topic_id, "ርዕሱ አልተገኘም", "Topic not found")
    db.delete(t)
    record(
        db,
        user=None,
        action="delete",
        entity="topic",
        entity_id=topic_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=topic_id)


@router.post("/topics/{topic_id}/verses", dependencies=[Depends(require_contributor)])
def attach_verses_to_topic(
    topic_id: int, payload: TopicAttach, request: Request, db: Session = Depends(get_db)
):
    t = get_or_404(db, Topic, topic_id, "ርዕሱ አልተገኘም", "Topic not found")

    valid_ids = {
        v.id for v in db.query(Verse.id).filter(Verse.id.in_(payload.verse_ids)).all()
    }
    missing = set(payload.verse_ids) - valid_ids
    if missing:
        raise err(404, "አንዳንድ ጥቅሶች አልተገኙም", f"Missing verse ids: {sorted(missing)}")

    existing = {
        tv.verse_id
        for tv in db.query(TopicVerse)
        .filter(
            TopicVerse.topic_id == topic_id, TopicVerse.verse_id.in_(payload.verse_ids)
        )
        .all()
    }

    created = 0
    for vid in payload.verse_ids:
        if vid in existing:
            continue
        db.add(TopicVerse(topic_id=topic_id, verse_id=vid, rank=payload.rank))
        created += 1

    record(
        db,
        user=None,
        action="update",
        entity="topic_verses",
        entity_id=topic_id,
        before=None,
        after={"added": created, "rank": payload.rank},
        request=request,
    )
    db.commit()
    return {"topic_id": topic_id, "added": created, "already_present": len(existing)}


@router.delete(
    "/topics/{topic_id}/verses/{verse_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def detach_verse_from_topic(
    topic_id: int, verse_id: int, request: Request, db: Session = Depends(get_db)
):
    tv = db.query(TopicVerse).filter_by(topic_id=topic_id, verse_id=verse_id).first()
    if not tv:
        raise err(404, "ግንኙነቱ አልተገኘም", "Topic-verse link not found")
    db.delete(tv)
    record(
        db,
        user=None,
        action="delete",
        entity="topic_verses",
        entity_id=topic_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=verse_id)


# ---------- Tags ----------


@router.post("/tags", status_code=201, dependencies=[Depends(require_contributor)])
def create_tag(payload: TagCreate, request: Request, db: Session = Depends(get_db)):
    duplicate_check(
        db,
        Tag,
        "slug",
        payload.slug,
        "ይህ slug አስቀድሞ አለ",
        f"Tag slug '{payload.slug}' already exists",
    )
    t = Tag(**payload.model_dump())
    db.add(t)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="tag",
        entity_id=t.id,
        before=None,
        after=payload.model_dump(),
        request=request,
    )
    db.commit()
    return TagOut.model_validate(t)


@router.delete(
    "/tags/{tag_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_tag(tag_id: int, request: Request, db: Session = Depends(get_db)):
    t = get_or_404(db, Tag, tag_id, "መለያው አልተገኘም", "Tag not found")
    db.delete(t)
    record(
        db,
        user=None,
        action="delete",
        entity="tag",
        entity_id=tag_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=tag_id)


@router.post(
    "/bible/{book}/{chapter}/{verse}/tags", dependencies=[Depends(require_contributor)]
)
def attach_tags_to_verse(
    book: str,
    chapter: int,
    verse: int,
    payload: VerseTagAttach,
    request: Request,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    from app.utils.book_resolver import resolve_book

    b = resolve_book(db, book)
    if not b:
        raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")
    tr = db.query(Translation).filter_by(code=translation).first()
    if not tr:
        raise err(404, "ትርጉሙ አልተገኘም", f"Translation not found: {translation}")

    v = (
        db.query(Verse)
        .filter_by(
            book_id=b.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=tr.id,
        )
        .first()
    )
    if not v:
        raise err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    tags = db.query(Tag).filter(Tag.slug.in_(payload.tag_slugs)).all()
    found_slugs = {t.slug for t in tags}
    missing = set(payload.tag_slugs) - found_slugs
    if missing:
        raise err(404, "አንዳንድ መለያዎች አልተገኙም", f"Unknown tags: {sorted(missing)}")

    existing = {
        vt.tag_id for vt in db.query(VerseTag).filter(VerseTag.verse_id == v.id).all()
    }

    created = 0
    for t in tags:
        if t.id in existing:
            continue
        db.add(VerseTag(verse_id=v.id, tag_id=t.id))
        created += 1

    record(
        db,
        user=None,
        action="update",
        entity="verse_tags",
        entity_id=v.id,
        before=None,
        after={"added": created, "slugs": payload.tag_slugs},
        request=request,
    )
    db.commit()
    return {"verse_id": v.id, "added": created, "already_present": len(existing)}


@router.delete(
    "/bible/{book}/{chapter}/{verse}/tags/{tag_slug}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def detach_tag_from_verse(
    book: str,
    chapter: int,
    verse: int,
    tag_slug: str,
    request: Request,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    from app.utils.book_resolver import resolve_book

    b = resolve_book(db, book)
    if not b:
        raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {book}")
    tr = db.query(Translation).filter_by(code=translation).first()
    if not tr:
        raise err(404, "ትርጉሙ አልተገኘም", "Translation not found")

    v = (
        db.query(Verse)
        .filter_by(
            book_id=b.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=tr.id,
        )
        .first()
    )
    if not v:
        raise err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    tag = db.query(Tag).filter_by(slug=tag_slug).first()
    if not tag:
        raise err(404, "መለያው አልተገኘም", f"Tag not found: {tag_slug}")

    vt = db.query(VerseTag).filter_by(verse_id=v.id, tag_id=tag.id).first()
    if not vt:
        raise err(404, "ግንኙነቱ አልተገኘም", "Tag-verse link not found")

    db.delete(vt)
    record(
        db,
        user=None,
        action="delete",
        entity="verse_tags",
        entity_id=v.id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=v.id)


def _verse_ref(v: Verse | None) -> dict | None:
    if not v:
        return None
    return {
        "book_slug": v.book.slug if v.book else None,
        "book_name_am": v.book.name_am if v.book else None,
        "chapter": v.chapter,
        "verse_number": v.verse_number,
        "text_am": v.text_am,
    }
