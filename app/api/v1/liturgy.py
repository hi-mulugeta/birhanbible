import json
from datetime import date as date_cls, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.utils.ethiopian_calendar import (
    gregorian_to_ethiopian,
    ethiopian_to_gregorian,
    ethiopian_month_name,
    is_fasting_day,
)
from app.models.liturgy import (
    LectionaryReading,
    VerseOfDay,
    Saint,
    Prayer,
    FeastDay,
)
from app.schemas.liturgy import (
    LectionaryReadingOut,
    VerseOfDayOut,
    SaintOut,
    PrayerOut,
    PrayerSummary,
    FeastDayOut,
)

from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.models.commentary import Commentary
from app.models.liturgy import LectionaryReading, VerseOfDay, Saint
from app.schemas.liturgy import (
    LectionaryReadingOut,
    VerseOfDayOut,
    SaintOut,
)
from app.schemas.envelope import PageResponse, paginate
from app.utils.book_resolver import resolve_book
from app.utils.amharic import to_ethiopic_numeral
from app.utils.ethiopian_calendar import (
    gregorian_to_ethiopian,
    ethiopian_month_name,
    is_fasting_day,
)

router = APIRouter(prefix="/liturgy", tags=["Liturgy"])


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error_am": am, "error_en": en})


def _eth_triple(d: date_cls) -> tuple[int, int, int, str]:
    y, m, day = gregorian_to_ethiopian(d)
    return y, m, day, ethiopian_month_name(m)


# ------------------------------------------------------------
# Lectionary
# ------------------------------------------------------------


def _expand_reading(db: Session, spec: dict, translation_code: str) -> dict:
    """Turn one reading spec into a fully expanded block with verse texts."""
    book = resolve_book(db, spec["book_slug"])
    if not book:
        return {**spec, "verses": [], "error": "book not found"}

    trans = db.query(Translation).filter_by(code=translation_code).first()
    if not trans:
        return {**spec, "verses": [], "error": "translation not found"}

    verses = (
        db.query(Verse)
        .filter(
            Verse.book_id == book.id,
            Verse.chapter == spec["chapter"],
            Verse.translation_id == trans.id,
            Verse.verse_number >= spec["start"],
            Verse.verse_number <= spec["end"],
        )
        .order_by(Verse.verse_number)
        .all()
    )

    return {
        "kind": spec["kind"],
        "book_slug": book.slug,
        "book_name_am": book.name_am,
        "chapter": spec["chapter"],
        "chapter_ethiopic": to_ethiopic_numeral(spec["chapter"]),
        "start": spec["start"],
        "end": spec["end"],
        "start_ethiopic": to_ethiopic_numeral(spec["start"]),
        "end_ethiopic": to_ethiopic_numeral(spec["end"]),
        "verses": [
            {
                "id": v.id,
                "verse_number": v.verse_number,
                "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
                "text_am": v.text_am,
                "commentary_count": len(v.commentaries),
            }
            for v in verses
        ],
    }


def _reading_out(
    db: Session, r: LectionaryReading, translation_code: str
) -> LectionaryReadingOut:
    specs = json.loads(r.readings_json)
    return LectionaryReadingOut(
        id=r.id,
        gregorian_date=r.gregorian_date,
        ethiopian_year=r.ethiopian_year,
        ethiopian_month=r.ethiopian_month,
        ethiopian_day=r.ethiopian_day,
        ethiopian_month_name=r.ethiopian_month_name,
        title_am=r.title_am,
        description_am=r.description_am,
        readings=[_expand_reading(db, s, translation_code) for s in specs],
    )


@router.get("/daily", response_model=LectionaryReadingOut | None)
def get_daily(
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Today's liturgical readings."""
    today = date_cls.today()
    r = (
        db.query(LectionaryReading)
        .filter(LectionaryReading.gregorian_date == today)
        .first()
    )
    if not r:
        return None
    return _reading_out(db, r, translation)


@router.get("/reading/{d}", response_model=LectionaryReadingOut | None)
def get_reading_by_date(
    d: date_cls,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Readings for a specific Gregorian date (YYYY-MM-DD)."""
    r = (
        db.query(LectionaryReading)
        .filter(LectionaryReading.gregorian_date == d)
        .first()
    )
    if not r:
        return None
    return _reading_out(db, r, translation)


# ------------------------------------------------------------
# Verse of the day
# ------------------------------------------------------------


def _vod_out(db: Session, v: VerseOfDay, translation_code: str) -> VerseOfDayOut:
    verse = db.get(Verse, v.verse_id) if v.verse_id else None
    # Only show the verse if it belongs to the requested translation;
    # otherwise fall back to any translation with the same reference.
    if verse and translation_code:
        trans = db.query(Translation).filter_by(code=translation_code).first()
        if trans and verse.translation_id != trans.id:
            verse = (
                db.query(Verse)
                .filter_by(
                    book_id=verse.book_id,
                    chapter=verse.chapter,
                    verse_number=verse.verse_number,
                    translation_id=trans.id,
                )
                .first()
            ) or verse

    return VerseOfDayOut(
        id=v.id,
        gregorian_date=v.gregorian_date,
        ethiopian_year=v.ethiopian_year,
        ethiopian_month=v.ethiopian_month,
        ethiopian_day=v.ethiopian_day,
        ethiopian_month_name=ethiopian_month_name(v.ethiopian_month),
        verse_id=verse.id if verse else None,
        verse_number=verse.verse_number if verse else None,
        verse_number_ethiopic=(
            to_ethiopic_numeral(verse.verse_number) if verse else None
        ),
        book_slug=verse.book.slug if verse else None,
        book_name_am=verse.book.name_am if verse else None,
        chapter=verse.chapter if verse else None,
        text_am=verse.text_am if verse else None,
        reflection_am=v.reflection_am,
        commentary_id=v.commentary_id,
    )


@router.get("/verse-of-day", response_model=VerseOfDayOut | None)
def get_verse_of_day(
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Today's featured verse."""
    today = date_cls.today()
    v = db.query(VerseOfDay).filter(VerseOfDay.gregorian_date == today).first()
    if not v:
        return None
    return _vod_out(db, v, translation)


# ------------------------------------------------------------
# Saints
# ------------------------------------------------------------


@router.get("/saints/today", response_model=list[SaintOut])
def saints_today(
    db: Session = Depends(get_db),
):
    """Saints commemorated today (matching Ethiopian month/day)."""
    _, m, d, _ = _eth_triple(date_cls.today())
    rows = (
        db.query(Saint)
        .filter(Saint.ethiopian_month == m, Saint.ethiopian_day == d)
        .order_by(Saint.name_am)
        .all()
    )
    return [SaintOut.model_validate(s) for s in rows]


@router.get("/saints/{d}", response_model=list[SaintOut])
def saints_for_date(
    d: date_cls,
    db: Session = Depends(get_db),
):
    """Saints commemorated on the Ethiopian equivalent of a Gregorian date."""
    _, m, day, _ = _eth_triple(d)
    rows = (
        db.query(Saint)
        .filter(Saint.ethiopian_month == m, Saint.ethiopian_day == day)
        .order_by(Saint.name_am)
        .all()
    )
    return [SaintOut.model_validate(s) for s in rows]


# app/api/v1/liturgy.py


@router.get("/saints", response_model=PageResponse[SaintOut])
def list_saints(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    month: int | None = Query(None, ge=1, le=13),
    db: Session = Depends(get_db),
):
    """Paginated list of all saints."""
    q = db.query(Saint)
    if month is not None:
        q = q.filter(Saint.ethiopian_month == month)
    total = q.count()
    items = (
        q.order_by(Saint.ethiopian_month, Saint.ethiopian_day, Saint.name_am)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return PageResponse[SaintOut](
        data=[SaintOut.model_validate(s) for s in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/saints/{slug}/detail", response_model=SaintOut)
def saint_detail(slug: str, db: Session = Depends(get_db)):
    """Full detail for one saint (by slug)."""
    s = db.query(Saint).filter_by(slug=slug).first()
    if not s:
        raise _err(404, "ቅዱሱ አልተገኘም", f"Saint not found: {slug}")
    return SaintOut.model_validate(s)


# ------------------------------------------------------------
# Calendar / fasting (public)
# ------------------------------------------------------------


@router.get("/fasting/today", response_model=dict)
def fasting_today():
    """Is today a fasting day?"""
    today = date_cls.today()
    is_fast, reason = is_fasting_day(today)
    y, m, d, mname = _eth_triple(today)
    return {
        "gregorian_date": today.isoformat(),
        "ethiopian": {
            "year": y,
            "month": m,
            "day": d,
            "month_name": mname,
            "display": f"{mname} {to_ethiopic_numeral(d)}, {to_ethiopic_numeral(y)} ዓ.ም.",
        },
        "is_fasting": is_fast,
        "reason_am": reason,
    }


from app.models.liturgy import Prayer, FeastDay
from app.schemas.liturgy import (
    PrayerOut,
    PrayerSummary,
    FeastDayOut,
)

# ------------------------------------------------------------
# Prayers
# ------------------------------------------------------------


@router.get("/prayers", response_model=PageResponse[PrayerSummary])
def list_prayers(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    category: str | None = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Prayer)
    if category:
        q = q.filter(Prayer.category == category)
    total = q.count()
    items = (
        q.order_by(Prayer.title_am).offset((page - 1) * per_page).limit(per_page).all()
    )
    return PageResponse[PrayerSummary](
        data=[PrayerSummary.model_validate(p) for p in items],
        meta=paginate(page, per_page, total),
    )


@router.get("/prayers/{slug}", response_model=PrayerOut)
def get_prayer(slug: str, db: Session = Depends(get_db)):
    p = db.query(Prayer).filter_by(slug=slug).first()
    if not p:
        raise _err(404, "ጸሎቱ አልተገኘም", f"Prayer not found: {slug}")
    return PrayerOut.model_validate(p)


# ------------------------------------------------------------
# Feast days + upgraded fasting
# ------------------------------------------------------------


def _feast_out(f: FeastDay) -> FeastDayOut:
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


def _feasts_on(db: Session, d: date_cls) -> list[FeastDay]:
    """
    Feast rows matching a Gregorian date.
    Matches by exact gregorian_date OR by the Ethiopian tuple of that date.
    """
    y, m, day = gregorian_to_ethiopian(d)
    rows = (
        db.query(FeastDay)
        .filter(
            (
                (FeastDay.gregorian_date == d)
                | ((FeastDay.ethiopian_month == m) & (FeastDay.ethiopian_day == day))
            )
        )
        .all()
    )
    return rows


@router.get("/fasting/today", response_model=dict, summary="Is today a fasting day?")
def fasting_today(db: Session = Depends(get_db)):
    """
    Combines weekly rules (Wed/Fri), fasting seasons, and the feast-days
    table (the "hybrid" fast/feast system).

    A feast with `breaks_fast=true` overrides the fast.
    """

    today = date_cls.today()
    is_fast, reason = is_fasting_day(today)
    y, m, day = gregorian_to_ethiopian(today)
    mname = ethiopian_month_name(m)

    feasts = _feasts_on(db, today)
    breaking = [f for f in feasts if f.breaks_fast]
    fast_starts = [f for f in feasts if f.kind == "fast_start"]
    fast_ends = [f for f in feasts if f.kind == "fast_end"]

    # Apply table overrides
    if fast_ends:
        is_fast = False
        reason = None
    if fast_starts:
        is_fast = True
        reason = fast_starts[0].name_am
    if breaking:
        is_fast = False
        reason = None

    return {
        "gregorian_date": today.isoformat(),
        "ethiopian": {
            "year": y,
            "month": m,
            "day": day,
            "month_name": mname,
            "display": f"{mname} {to_ethiopic_numeral(day)}, {to_ethiopic_numeral(y)} ዓ.ም.",
        },
        "is_fasting": is_fast,
        "reason_am": reason,
        "feasts_today": [_feast_out(f) for f in feasts],
    }


@router.get("/feasts/upcoming", response_model=list[FeastDayOut])
def upcoming_feasts(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    """
    Feasts (kind='feast') within the next N days.
    Expands each Ethiopian date to the corresponding Gregorian date
    for the current Ethiopian year (and next, if the range crosses).
    """
    today = date_cls.today()
    horizon = today + timedelta(days=days)
    ty, tm, td = gregorian_to_ethiopian(today)
    ny, _, _ = gregorian_to_ethiopian(horizon)

    rows = (
        db.query(FeastDay)
        .filter(FeastDay.kind == "feast")
        .filter(
            (FeastDay.ethiopian_year.is_(None))
            | (FeastDay.ethiopian_year.in_([ty, ny]))
        )
        .all()
    )

    out: list[FeastDayOut] = []
    for f in rows:
        # Compute the Gregorian date for the current Ethiopian year (and next)
        for year in {ty, ny}:
            try:
                g = ethiopian_to_gregorian(year, f.ethiopian_month, f.ethiopian_day)
            except Exception:
                continue
            if today <= g <= horizon:
                out.append(_feast_out(f).model_copy(update={"gregorian_date": g}))
                break

    out.sort(key=lambda x: (x.gregorian_date or date_cls.max))
    return out


@router.get("/calendar/{year}", response_model=dict)
def calendar_for_year(
    year: int,
    db: Session = Depends(get_db),
):
    """
    Full-year calendar of feasts and fasts for a given Ethiopian year.
    Returns each month with its feasts + a summary.
    """
    if not (2000 <= year <= 2100):
        raise _err(
            400, "ዓመቱ ከሚፈቀደው ክልል ውጪ ነው", "Year must be between 2000 and 2100 E.C."
        )

    rows = (
        db.query(FeastDay)
        .filter((FeastDay.ethiopian_year == year) | (FeastDay.ethiopian_year.is_(None)))
        .order_by(FeastDay.ethiopian_month, FeastDay.ethiopian_day)
        .all()
    )

    by_month: dict[int, list[FeastDayOut]] = {}
    for f in rows:
        # Compute the Gregorian date for this year
        try:
            g = ethiopian_to_gregorian(year, f.ethiopian_month, f.ethiopian_day)
        except Exception:
            g = None
        item = _feast_out(f).model_copy(update={"gregorian_date": g})
        by_month.setdefault(f.ethiopian_month, []).append(item)

    months = []
    for m in range(1, 14):
        months.append(
            {
                "month": m,
                "month_name": ethiopian_month_name(m),
                "feasts": by_month.get(m, []),
            }
        )

    return {
        "ethiopian_year": year,
        "gregorian_new_year": ethiopian_to_gregorian(year, 1, 1).isoformat(),
        "months": months,
    }


# Also add helper import at top of file
