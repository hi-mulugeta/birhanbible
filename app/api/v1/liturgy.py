import json
from datetime import date as date_cls, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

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
