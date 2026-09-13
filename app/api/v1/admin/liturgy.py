import json
from datetime import date as date_cls
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Verse
from app.models.liturgy import LectionaryReading, VerseOfDay, Saint
from app.schemas.admin import DeleteResult
from app.schemas.liturgy import (
    LectionaryReadingCreate,
    VerseOfDayCreate,
    SaintCreate,
    SaintUpdate,
    SaintOut,
)
from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check
from app.services.audit import record
from app.utils.ethiopian_calendar import (
    gregorian_to_ethiopian,
    ethiopian_month_name,
)

router = APIRouter(prefix="/liturgy", tags=["Admin · Liturgy"])


# ---------- Lectionary ----------


@router.post("/readings", status_code=201, dependencies=[Depends(require_contributor)])
def create_reading(
    payload: LectionaryReadingCreate, request: Request, db: Session = Depends(get_db)
):
    if (
        db.query(LectionaryReading)
        .filter_by(gregorian_date=payload.gregorian_date)
        .first()
    ):
        raise err(
            409,
            "ይህ ቀን አስቀድሞ አለ",
            f"Reading already exists for {payload.gregorian_date}",
        )

    y, m, d = gregorian_to_ethiopian(payload.gregorian_date)
    r = LectionaryReading(
        gregorian_date=payload.gregorian_date,
        ethiopian_year=y,
        ethiopian_month=m,
        ethiopian_day=d,
        ethiopian_month_name=ethiopian_month_name(m),
        title_am=payload.title_am,
        description_am=payload.description_am,
        readings_json=json.dumps(
            [s.model_dump() for s in payload.readings], ensure_ascii=False
        ),
    )
    db.add(r)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="lectionary_reading",
        entity_id=r.id,
        before=None,
        after={"gregorian_date": str(payload.gregorian_date)},
        request=request,
    )
    db.commit()
    return {
        "id": r.id,
        "gregorian_date": str(r.gregorian_date),
        "ethiopian": f"{r.ethiopian_month_name} {d}, {y} ዓ.ም.",
    }


@router.delete(
    "/readings/{reading_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_reading(reading_id: int, request: Request, db: Session = Depends(get_db)):
    r = get_or_404(
        db, LectionaryReading, reading_id, "ምንባቡ አልተገኘም", "Reading not found"
    )
    db.delete(r)
    record(
        db,
        user=None,
        action="delete",
        entity="lectionary_reading",
        entity_id=reading_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=reading_id)


# ---------- Verse of the day ----------


@router.post(
    "/verse-of-day", status_code=201, dependencies=[Depends(require_contributor)]
)
def create_verse_of_day(
    payload: VerseOfDayCreate, request: Request, db: Session = Depends(get_db)
):
    if db.query(VerseOfDay).filter_by(gregorian_date=payload.gregorian_date).first():
        raise err(
            409,
            "ይህ ቀን አስቀድሞ አለ",
            f"Verse of day already exists for {payload.gregorian_date}",
        )

    if not db.get(Verse, payload.verse_id):
        raise err(404, "ጥቅሱ አልተገኘም", "Verse not found")

    y, m, d = gregorian_to_ethiopian(payload.gregorian_date)
    v = VerseOfDay(
        gregorian_date=payload.gregorian_date,
        ethiopian_year=y,
        ethiopian_month=m,
        ethiopian_day=d,
        verse_id=payload.verse_id,
        reflection_am=payload.reflection_am,
        commentary_id=payload.commentary_id,
    )
    db.add(v)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="verse_of_day",
        entity_id=v.id,
        before=None,
        after={"gregorian_date": str(payload.gregorian_date)},
        request=request,
    )
    db.commit()
    return {"id": v.id, "gregorian_date": str(v.gregorian_date)}


@router.delete(
    "/verse-of-day/{vod_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_verse_of_day(vod_id: int, request: Request, db: Session = Depends(get_db)):
    v = get_or_404(db, VerseOfDay, vod_id, "የዕለቱ ጥቅስ አልተገኘም", "Verse of day not found")
    db.delete(v)
    record(
        db,
        user=None,
        action="delete",
        entity="verse_of_day",
        entity_id=vod_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=vod_id)


# ---------- Saints ----------


@router.post(
    "/saints",
    response_model=SaintOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_saint(payload: SaintCreate, request: Request, db: Session = Depends(get_db)):
    existing = (
        db.query(Saint)
        .filter_by(
            slug=payload.slug,
            ethiopian_month=payload.ethiopian_month,
            ethiopian_day=payload.ethiopian_day,
        )
        .first()
    )
    if existing:
        raise err(
            409,
            "ይህ ቅዱስ በዚህ ቀን አስቀድሞ ተመዝግቧል",
            "Saint already exists for this commemoration",
        )

    s = Saint(**payload.model_dump())
    db.add(s)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="saint",
        entity_id=s.id,
        before=None,
        after={
            "slug": s.slug,
            "ethiopian_date": f"{s.ethiopian_month}/{s.ethiopian_day}",
        },
        request=request,
    )
    db.commit()
    db.refresh(s)
    return SaintOut.model_validate(s)


@router.patch(
    "/saints/{saint_id}",
    response_model=SaintOut,
    dependencies=[Depends(require_contributor)],
)
def update_saint(
    saint_id: int, payload: SaintUpdate, request: Request, db: Session = Depends(get_db)
):
    s = get_or_404(db, Saint, saint_id, "ቅዱሱ አልተገኘም", "Saint not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="saint",
        entity_id=s.id,
        before=None,
        after=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(s)
    return SaintOut.model_validate(s)


@router.delete(
    "/saints/{saint_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_saint(saint_id: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, Saint, saint_id, "ቅዱሱ አልተገኘም", "Saint not found")
    db.delete(s)
    record(
        db,
        user=None,
        action="delete",
        entity="saint",
        entity_id=saint_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=saint_id)
