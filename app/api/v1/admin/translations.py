from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Translation
from app.schemas.bible import TranslationOut
from app.schemas.admin import (
    TranslationCreate,
    TranslationUpdate,
    DeleteResult,
)
from app.core.deps import require_admin
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check

router = APIRouter(prefix="/translations", tags=["Admin · Translations"])


@router.post(
    "",
    response_model=TranslationOut,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_translation(payload: TranslationCreate, db: Session = Depends(get_db)):
    """Create a new translation. Admin only."""
    duplicate_check(
        db,
        Translation,
        "code",
        payload.code,
        "ይህ ኮድ አስቀድሞ አለ",
        f"Translation code '{payload.code}' already exists",
    )
    t = Translation(**payload.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.patch(
    "/{translation_id}",
    response_model=TranslationOut,
    dependencies=[Depends(require_admin)],
)
def update_translation(
    translation_id: int, payload: TranslationUpdate, db: Session = Depends(get_db)
):
    """Update a translation. Admin only."""
    t = get_or_404(
        db, Translation, translation_id, "ትርጉሙ አልተገኘም", "Translation not found"
    )

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(t, k, v)

    db.commit()
    db.refresh(t)
    return t


@router.delete(
    "/{translation_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_admin)],
)
def delete_translation(
    translation_id: int, force: bool = Query(False), db: Session = Depends(get_db)
):
    """
    Delete a translation. Admin only.
    If the translation has verses, requires ?force=true.
    """
    t = get_or_404(
        db, Translation, translation_id, "ትርጉሙ አልተገኘም", "Translation not found"
    )

    verse_count = db.query(Translation).filter(Translation.id == translation_id).count()
    # real check: verses referencing this translation
    from app.models.bible import Verse

    in_use = db.query(Verse).filter(Verse.translation_id == translation_id).count()
    if in_use and not force:
        raise err(
            409,
            f"ይህ ትርጉም {in_use} ጥቅሶች አሉት። ለመሰረዝ ?force=true ይጠቀሙ",
            f"Translation has {in_use} verses. Use ?force=true to delete anyway",
        )

    # cascade manually if forced
    if in_use:
        db.query(Verse).filter(Verse.translation_id == translation_id).delete(
            synchronize_session=False
        )

    db.delete(t)
    db.commit()
    return DeleteResult(deleted=True, id=translation_id)
