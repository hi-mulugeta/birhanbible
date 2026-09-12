from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.commentary import Author, Commentary, CommentarySource
from app.schemas.commentary import AuthorOut
from app.schemas.admin import AuthorCreate, AuthorUpdate, DeleteResult
from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check
from app.services.audit import record, snapshot

router = APIRouter(prefix="/authors", tags=["Admin · Authors"])


_AUTHOR_FIELDS = [
    "slug",
    "name_am",
    "name_en",
    "name_original",
    "era",
    "birth_year",
    "death_year",
    "bio_am",
    "bio_en",
    "image_url",
    "ethiopian_venerated",
]


@router.post(
    "",
    response_model=AuthorOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_author(
    payload: AuthorCreate, request: Request, db: Session = Depends(get_db)
):
    """Create a new author (Church Father). Contributor or admin."""
    duplicate_check(
        db,
        Author,
        "slug",
        payload.slug,
        "ይህ slug አስቀድሞ አለ",
        f"Author slug '{payload.slug}' already exists",
    )
    a = Author(**payload.model_dump())
    db.add(a)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="author",
        entity_id=a.id,
        before=None,
        after=snapshot(a, _AUTHOR_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(a)
    return a


@router.patch(
    "/{author_id}",
    response_model=AuthorOut,
    dependencies=[Depends(require_contributor)],
)
def update_author(
    author_id: int,
    payload: AuthorUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    a = get_or_404(db, Author, author_id, "ደራሲው አልተገኘም", "Author not found")
    before = snapshot(a, _AUTHOR_FIELDS)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(a, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="author",
        entity_id=a.id,
        before=before,
        after=snapshot(a, _AUTHOR_FIELDS),
        request=request,
    )
    db.commit()
    db.refresh(a)
    return a


@router.delete(
    "/{author_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_author(
    author_id: int,
    request: Request,
    force: bool = Query(False),
    db: Session = Depends(get_db),
):
    a = get_or_404(db, Author, author_id, "ደራሲው አልተገኘም", "Author not found")

    c_count = db.query(Commentary).filter_by(author_id=author_id).count()
    s_count = db.query(CommentarySource).filter_by(author_id=author_id).count()

    if (c_count or s_count) and not force:
        raise err(
            409,
            f"ደራሲው {c_count} ትርጓሜዎችና {s_count} ምንጮች አሉት። ለመሰረዝ ?force=true ይጠቀሙ",
            f"Author has {c_count} commentaries and {s_count} sources. Use ?force=true.",
        )

    before = snapshot(a, _AUTHOR_FIELDS)
    if c_count:
        db.query(Commentary).filter_by(author_id=author_id).update(
            {"author_id": None}, synchronize_session=False
        )
    if s_count:
        db.query(CommentarySource).filter_by(author_id=author_id).update(
            {"author_id": None}, synchronize_session=False
        )

    db.delete(a)
    record(
        db,
        user=None,
        action="delete",
        entity="author",
        entity_id=author_id,
        before=before,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=author_id)
