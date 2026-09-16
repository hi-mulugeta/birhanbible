from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.models.commentary import Commentary, Author, CommentarySource
from app.schemas.commentary import CommentaryOut, Pagination
from app.schemas.admin import (
    CommentaryCreate,
    CommentaryUpdate,
    CommentaryBulkCreate,
    DeleteResult,
)

from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404
from app.services.audit import record, snapshot
from app.schemas.envelope import PageResponse, paginate

router = APIRouter(prefix="/commentaries", tags=["Admin · Commentaries"])


_COMM_FIELDS = [
    "verse_id",
    "author_id",
    "source_id",
    "content_am",
    "content_original",
    "excerpt_am",
    "word_count",
    "is_verified",
]


def _resolve_verse(db: Session, verse_id: int) -> Verse:
    v = db.get(Verse, verse_id)
    if not v:
        raise err(404, "ጥቅሱ አልተገኘም", f"Verse not found: {verse_id}")
    return v


@router.post(
    "",
    response_model=CommentaryOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_commentary(
    payload: CommentaryCreate, request: Request, db: Session = Depends(get_db)
):
    _resolve_verse(db, payload.verse_id)
    if payload.author_id:
        get_or_404(
            db,
            Author,
            payload.author_id,
            "ደራሲው አልተገኘም",
            f"Author not found: {payload.author_id}",
        )
    if payload.source_id:
        get_or_404(
            db,
            CommentarySource,
            payload.source_id,
            "ምንጩ አልተገኘም",
            f"Source not found: {payload.source_id}",
        )

    c = Commentary(
        verse_id=payload.verse_id,
        author_id=payload.author_id,
        source_id=payload.source_id,
        content_am=payload.content_am,
        content_original=payload.content_original,
        excerpt_am=payload.excerpt_am or payload.content_am[:300],
        word_count=len(payload.content_am.split()),
        is_verified=payload.is_verified,
    )
    db.add(c)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="commentary",
        entity_id=c.id,
        before=None,
        after=snapshot(c, _COMM_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(c)
    return c


@router.post(
    "/bulk",
    response_model=dict,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def bulk_create_commentaries(
    payload: CommentaryBulkCreate, request: Request, db: Session = Depends(get_db)
):
    """
    Bulk-insert commentaries for many verses in one chapter.
    Each item: {"verse": 3, "content_am": "...", "excerpt_am": "..."}
    """
    book = db.query(Book).filter_by(slug=payload.book_slug).first()
    if not book:
        raise err(404, "መጽሐፉ አልተገኘም", f"Book not found: {payload.book_slug}")

    trans = db.query(Translation).filter_by(code=payload.translation_code).first()
    if not trans:
        raise err(
            404, "ትርጉሙ አልተገኘም", f"Translation not found: {payload.translation_code}"
        )

    author_id = None
    if payload.author_slug:
        a = db.query(Author).filter_by(slug=payload.author_slug).first()
        if not a:
            raise err(404, "ደራሲው አልተገኘም", f"Author not found: {payload.author_slug}")
        author_id = a.id

    if payload.source_id:
        get_or_404(
            db,
            CommentarySource,
            payload.source_id,
            "ምንጩ አልተገኘም",
            f"Source not found: {payload.source_id}",
        )

    created = 0
    skipped = 0
    for item in payload.commentaries:
        vnum = item.get("verse")
        content = item.get("content_am")
        if not vnum or not content:
            skipped += 1
            continue

        verse = (
            db.query(Verse)
            .filter_by(
                book_id=book.id,
                chapter=payload.chapter,
                verse_number=vnum,
                translation_id=trans.id,
            )
            .first()
        )
        if not verse:
            skipped += 1
            continue

        c = Commentary(
            verse_id=verse.id,
            author_id=author_id,
            source_id=payload.source_id,
            content_am=content,
            excerpt_am=item.get("excerpt_am") or content[:300],
            word_count=len(content.split()),
            is_verified=payload.is_verified,
        )
        db.add(c)
        created += 1

    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="commentary_bulk",
        entity_id=None,
        before=None,
        after={
            "book": payload.book_slug,
            "chapter": payload.chapter,
            "author_slug": payload.author_slug,
            "source_id": payload.source_id,
            "count": created,
            "skipped": skipped,
        },
        request=request,
    )
    db.commit()
    return {
        "created": created,
        "skipped": skipped,
        "book": book.slug,
        "chapter": payload.chapter,
        "author_slug": payload.author_slug,
        "is_verified": payload.is_verified,
    }


@router.get(
    "",
    response_model=PageResponse[CommentaryOut],
    dependencies=[Depends(require_contributor)],
)
def list_commentaries(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    author_id: int | None = Query(None),
    source_id: int | None = Query(None),
    is_verified: bool | None = Query(None),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all commentaries."""
    q = db.query(Commentary)
    if author_id:
        q = q.filter(Commentary.author_id == author_id)
    if source_id:
        q = q.filter(Commentary.source_id == source_id)
    if is_verified is not None:
        q = q.filter(Commentary.is_verified.is_(is_verified))
    total = q.count()
    items = (
        q.order_by(Commentary.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[CommentaryOut](
        data=[CommentaryOut.model_validate(c) for c in items],
        meta=paginate(page, per_page, total),
    )


@router.patch(
    "/{commentary_id}",
    response_model=CommentaryOut,
    dependencies=[Depends(require_contributor)],
)
def update_commentary(
    commentary_id: int,
    payload: CommentaryUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    c = get_or_404(
        db, Commentary, commentary_id, "ትርጓሜው አልተገኘም", "Commentary not found"
    )

    if payload.author_id is not None:
        get_or_404(
            db,
            Author,
            payload.author_id,
            "ደራሲው አልተገኘም",
            f"Author not found: {payload.author_id}",
        )
    if payload.source_id is not None:
        get_or_404(
            db,
            CommentarySource,
            payload.source_id,
            "ምንጩ አልተገኘም",
            f"Source not found: {payload.source_id}",
        )

    before = snapshot(c, _COMM_FIELDS)
    data = payload.model_dump(exclude_unset=True)
    if "content_am" in data:
        c.content_am = data["content_am"]
        c.word_count = len(data["content_am"].split())
        if not data.get("excerpt_am") and not c.excerpt_am:
            c.excerpt_am = data["content_am"][:300]
    for k, v in data.items():
        if k == "content_am":
            continue
        setattr(c, k, v)

    record(
        db,
        user=None,
        action="update",
        entity="commentary",
        entity_id=c.id,
        before=before,
        after=snapshot(c, _COMM_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(c)
    return c


@router.delete(
    "/{commentary_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_commentary(
    commentary_id: int, request: Request, db: Session = Depends(get_db)
):
    c = get_or_404(
        db, Commentary, commentary_id, "ትርጓሜው አልተገኘም", "Commentary not found"
    )
    before = snapshot(c, _COMM_FIELDS)
    db.delete(c)
    record(
        db,
        user=None,
        action="delete",
        entity="commentary",
        entity_id=commentary_id,
        before=before,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=commentary_id)
