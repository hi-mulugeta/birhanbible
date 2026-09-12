from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.commentary import CommentarySource, Commentary, Author
from app.schemas.admin import (
    CommentarySourceCreate,
    CommentarySourceUpdate,
    CommentarySourceOut,
    DeleteResult,
)
from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404
from app.services.audit import record, snapshot

router = APIRouter(prefix="/commentary-sources", tags=["Admin · Sources"])


_SOURCE_FIELDS = [
    "title_am",
    "title_en",
    "author_id",
    "source_type",
    "original_language",
    "translator_am",
    "publication_info",
]


@router.post(
    "",
    response_model=CommentarySourceOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_source(
    payload: CommentarySourceCreate, request: Request, db: Session = Depends(get_db)
):
    if payload.author_id:
        get_or_404(
            db,
            Author,
            payload.author_id,
            "ደራሲው አልተገኘም",
            f"Author not found: {payload.author_id}",
        )

    s = CommentarySource(**payload.model_dump())
    db.add(s)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="commentary_source",
        entity_id=s.id,
        before=None,
        after=snapshot(s, _SOURCE_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(s)
    return s


@router.patch(
    "/{source_id}",
    response_model=CommentarySourceOut,
    dependencies=[Depends(require_contributor)],
)
def update_source(
    source_id: int,
    payload: CommentarySourceUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    s = get_or_404(db, CommentarySource, source_id, "ምንጩ አልተገኘም", "Source not found")

    if payload.author_id is not None:
        get_or_404(
            db,
            Author,
            payload.author_id,
            "ደራሲው አልተገኘም",
            f"Author not found: {payload.author_id}",
        )

    before = snapshot(s, _SOURCE_FIELDS)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="commentary_source",
        entity_id=s.id,
        before=before,
        after=snapshot(s, _SOURCE_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(s)
    return s


@router.delete(
    "/{source_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_source(
    source_id: int,
    request: Request,
    force: bool = Query(False),
    db: Session = Depends(get_db),
):
    s = get_or_404(db, CommentarySource, source_id, "ምንጩ አልተገኘም", "Source not found")

    c_count = db.query(Commentary).filter_by(source_id=source_id).count()
    if c_count and not force:
        raise err(
            409,
            f"ምንጩ {c_count} ትርጓሜዎች አሉት። ለመሰረዝ ?force=true ይጠቀሙ",
            f"Source has {c_count} commentaries. Use ?force=true.",
        )

    before = snapshot(s, _SOURCE_FIELDS)
    if c_count:
        db.query(Commentary).filter_by(source_id=source_id).update(
            {"source_id": None}, synchronize_session=False
        )
    db.delete(s)
    record(
        db,
        user=None,
        action="delete",
        entity="commentary_source",
        entity_id=source_id,
        before=before,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=source_id)
