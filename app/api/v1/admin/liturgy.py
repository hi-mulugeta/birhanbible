import json
from datetime import date as date_cls
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from app.models.liturgy import (
    LectionaryReading,
    VerseOfDay,
    Saint,
    Prayer,
    FeastDay,
)
from app.schemas.liturgy import (
    LectionaryReadingCreate,
    VerseOfDayCreate,
    SaintCreate,
    SaintUpdate,
    SaintOut,
    PrayerCreate,
    PrayerUpdate,
    PrayerOut,
    FeastDayCreate,
    FeastDayUpdate,
    FeastDayOut,
)
from app.utils.ethiopian_calendar import (
    gregorian_to_ethiopian,
    ethiopian_to_gregorian,
    ethiopian_month_name,
)
from app.utils.ethiopian_calendar import ethiopian_month_name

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
from app.schemas.envelope import PageResponse, paginate

from app.core.deps import require_contributor
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check
from app.services.audit import record
from app.utils.ethiopian_calendar import (
    gregorian_to_ethiopian,
    ethiopian_to_gregorian,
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


# ---------- Prayers ----------


@router.post(
    "/prayers",
    response_model=PrayerOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_prayer(
    payload: PrayerCreate, request: Request, db: Session = Depends(get_db)
):
    duplicate_check(
        db,
        Prayer,
        "slug",
        payload.slug,
        "ይህ slug አስቀድሞ አለ",
        f"Prayer slug '{payload.slug}' already exists",
    )
    p = Prayer(**payload.model_dump())
    db.add(p)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="prayer",
        entity_id=p.id,
        before=None,
        after={"slug": p.slug},
        request=request,
    )
    db.commit()
    db.refresh(p)
    return PrayerOut.model_validate(p)


@router.patch(
    "/prayers/{prayer_id}",
    response_model=PrayerOut,
    dependencies=[Depends(require_contributor)],
)
def update_prayer(
    prayer_id: int,
    payload: PrayerUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    p = get_or_404(db, Prayer, prayer_id, "ጸሎቱ አልተገኘም", "Prayer not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="prayer",
        entity_id=p.id,
        before=None,
        after=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(p)
    return PrayerOut.model_validate(p)


@router.delete(
    "/prayers/{prayer_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_prayer(prayer_id: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Prayer, prayer_id, "ጸሎቱ አልተገኘም", "Prayer not found")
    db.delete(p)
    record(
        db,
        user=None,
        action="delete",
        entity="prayer",
        entity_id=prayer_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=prayer_id)


# ---------- Feast days ----------


@router.post(
    "/feast-days",
    response_model=FeastDayOut,
    status_code=201,
    dependencies=[Depends(require_contributor)],
)
def create_feast_day(
    payload: FeastDayCreate, request: Request, db: Session = Depends(get_db)
):
    existing = (
        db.query(FeastDay)
        .filter_by(
            ethiopian_month=payload.ethiopian_month,
            ethiopian_day=payload.ethiopian_day,
            name_am=payload.name_am,
        )
        .first()
    )
    if existing:
        raise err(
            409,
            "ይህ በዓል አስቀድሞ አለ",
            "Feast already exists for this Ethiopian date and name",
        )

    g = payload.gregorian_date
    if g is None:
        # Fill in the Gregorian date for the *current* Ethiopian year
        ty, _, _ = gregorian_to_ethiopian(date_cls.today())
        try:
            g = ethiopian_to_gregorian(
                ty, payload.ethiopian_month, payload.ethiopian_day
            )
        except Exception:
            g = None

    f = FeastDay(
        gregorian_date=g,
        ethiopian_month=payload.ethiopian_month,
        ethiopian_day=payload.ethiopian_day,
        kind=payload.kind,
        name_am=payload.name_am,
        name_en=payload.name_en,
        description_am=payload.description_am,
        breaks_fast=payload.breaks_fast,
    )
    db.add(f)
    db.flush()
    record(
        db,
        user=None,
        action="create",
        entity="feast_day",
        entity_id=f.id,
        before=None,
        after={
            "name_am": f.name_am,
            "ethiopian_month": f.ethiopian_month,
            "ethiopian_day": f.ethiopian_day,
            "kind": f.kind,
        },
        request=request,
    )
    db.commit()
    db.refresh(f)
    return FeastDayOut(
        id=f.id,
        gregorian_date=f.gregorian_date,
        ethiopian_month=f.ethiopian_month,
        ethiopian_day=f.ethiopian_day,
        ethiopian_month_name=ethiopian_month_name(f.ethiopian_month),
        kind=f.kind,
        name_am=f.name_am,
        name_en=f.name_en,
        description_am=f.description_am,
        breaks_fast=f.breaks_fast,
    )


@router.patch(
    "/feast-days/{feast_id}",
    response_model=FeastDayOut,
    dependencies=[Depends(require_contributor)],
)
def update_feast_day(
    feast_id: int,
    payload: FeastDayUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    f = get_or_404(db, FeastDay, feast_id, "በዓሉ አልተገኘም", "Feast not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(f, k, v)
    record(
        db,
        user=None,
        action="update",
        entity="feast_day",
        entity_id=f.id,
        before=None,
        after=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(f)
    return FeastDayOut(
        id=f.id,
        gregorian_date=f.gregorian_date,
        ethiopian_month=f.ethiopian_month,
        ethiopian_day=f.ethiopian_day,
        ethiopian_month_name=ethiopian_month_name(f.ethiopian_month),
        kind=f.kind,
        name_am=f.name_am,
        name_en=f.name_en,
        description_am=f.description_am,
        breaks_fast=f.breaks_fast,
    )


@router.delete(
    "/feast-days/{feast_id}",
    response_model=DeleteResult,
    dependencies=[Depends(require_contributor)],
)
def delete_feast_day(feast_id: int, request: Request, db: Session = Depends(get_db)):
    f = get_or_404(db, FeastDay, feast_id, "በዓሉ አልተገኘም", "Feast not found")
    db.delete(f)
    record(
        db,
        user=None,
        action="delete",
        entity="feast_day",
        entity_id=feast_id,
        before=None,
        after=None,
        request=request,
    )
    db.commit()
    return DeleteResult(deleted=True, id=feast_id)


# ============================================================
# Admin list endpoints — paginated views for the admin UI
# ============================================================


@router.get(
    "/readings",
    response_model=PageResponse[dict],
    dependencies=[Depends(require_contributor)],
)
def list_readings_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all lectionary readings."""
    q = db.query(LectionaryReading)
    total = q.count()
    items = (
        q.order_by(LectionaryReading.gregorian_date.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[dict](
        data=[
            {
                "id": r.id,
                "gregorian_date": r.gregorian_date.isoformat(),
                "ethiopian_year": r.ethiopian_year,
                "ethiopian_month": r.ethiopian_month,
                "ethiopian_day": r.ethiopian_day,
                "ethiopian_month_name": r.ethiopian_month_name,
                "title_am": r.title_am,
                "description_am": r.description_am,
                "reading_count": len(json.loads(r.readings_json or "[]")),
            }
            for r in items
        ],
        meta=paginate(page, per_page, total),
    )


@router.get(
    "/verse-of-day",
    response_model=PageResponse[dict],
    dependencies=[Depends(require_contributor)],
)
def list_votd_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all verse-of-day entries."""
    q = db.query(VerseOfDay)
    total = q.count()
    items = (
        q.order_by(VerseOfDay.gregorian_date.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    data = []
    for v in items:
        verse = db.get(Verse, v.verse_id) if v.verse_id else None
        data.append(
            {
                "id": v.id,
                "gregorian_date": v.gregorian_date.isoformat(),
                "ethiopian_month": v.ethiopian_month,
                "ethiopian_day": v.ethiopian_day,
                "verse_id": v.verse_id,
                "book_slug": verse.book.slug if verse and verse.book else None,
                "book_name_am": verse.book.name_am if verse and verse.book else None,
                "chapter": verse.chapter if verse else None,
                "verse_number": verse.verse_number if verse else None,
                "text_am": verse.text_am if verse else None,
                "reflection_am": v.reflection_am,
            }
        )

    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )


@router.get(
    "/feast-days",
    response_model=PageResponse[dict],
    dependencies=[Depends(require_contributor)],
)
def list_feast_days_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all feast days, ordered by Ethiopian month/day."""
    q = db.query(FeastDay)
    total = q.count()
    items = (
        q.order_by(FeastDay.ethiopian_month, FeastDay.ethiopian_day)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    data = []
    for f in items:
        data.append(
            {
                "id": f.id,
                "gregorian_date": (
                    f.gregorian_date.isoformat() if f.gregorian_date else None
                ),
                "ethiopian_month": f.ethiopian_month,
                "ethiopian_day": f.ethiopian_day,
                "ethiopian_month_name": ethiopian_month_name(f.ethiopian_month),
                "kind": f.kind,
                "name_am": f.name_am,
                "name_en": f.name_en,
                "description_am": f.description_am,
                "breaks_fast": f.breaks_fast,
            }
        )

    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )


@router.get(
    "/prayers",
    response_model=PageResponse[dict],
    dependencies=[Depends(require_contributor)],
)
def list_prayers_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Paginated admin view of all prayers."""
    q = db.query(Prayer)
    total = q.count()
    items = (
        q.order_by(Prayer.title_am).offset((page - 1) * per_page).limit(per_page).all()
    )

    data = [
        {
            "id": p.id,
            "slug": p.slug,
            "title_am": p.title_am,
            "title_en": p.title_en,
            "category": p.category,
            "source_am": p.source_am,
            "word_count": len((p.body_am or "").split()),
        }
        for p in items
    ]

    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )
