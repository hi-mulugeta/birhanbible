from fastapi import APIRouter, Depends, HTTPException, Query, Path
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.schemas.bible import BookOut, ChapterOut, VerseOut, TranslationOut
from app.utils.amharic import to_ethiopic_numeral
from app.utils.book_resolver import resolve_book
from app.utils.verse_ref import parse_verse_spec

router = APIRouter(prefix="/bible", tags=["Bible"])


# ---------- helpers ----------


def _book_out(book: Book) -> dict:
    return {
        **BookOut.model_validate(book).model_dump(),
        "position_ethiopic": to_ethiopic_numeral(book.position),
    }


def _translation_out(t: Translation) -> dict:
    return TranslationOut.model_validate(t).model_dump()


# ============================================================
# TIER 1 — LITERAL / FIXED-PREFIX ROUTES
# ============================================================


@router.get("/books", response_model=dict, summary="List Bible books")
def list_books(
    testament: str | None = Query(None, pattern="^(OT|NT)$"),
    include_deuterocanonical: bool = True,
    db: Session = Depends(get_db),
):
    """
    List every book in the Bible canon.

    **Amharic:** ሁሉንም የመጽሐፍ ቅዱስ መጻሕፍት ይዘረዝራል።

    **Filters**
    - `testament`: `OT` or `NT`
    - `include_deuterocanonical`: hide deuterocanonical books if false
    """

    q = db.query(Book)
    if testament:
        q = q.filter(Book.testament == testament)
    if not include_deuterocanonical:
        q = q.filter(Book.is_deuterocanonical.is_(False))

    books = q.order_by(Book.testament.desc(), Book.position).all()
    return {"books": [_book_out(b) for b in books]}


@router.get("/translations", response_model=list[TranslationOut])
def list_translations(db: Session = Depends(get_db)):
    """List available Bible translations (Amharic, English, ...)."""
    return db.query(Translation).order_by(Translation.code).all()


@router.get("/books/{slug}", response_model=BookOut)
def get_book(slug: str, db: Session = Depends(get_db)):
    """Get one book by slug. Accepts slug / Amharic name / abbreviation."""
    book = resolve_book(db, slug)
    if not book:
        raise HTTPException(
            404,
            detail={"error_am": "መጽሐፉ አልተገኘም", "error_en": f"Book not found: {slug}"},
        )
    return book


@router.get("/books/{slug}/chapters/{chapter}", response_model=ChapterOut)
def get_chapter(
    slug: str,
    chapter: int,
    translation: str = Query("AMH1954"),
    with_counts: bool = True,
    db: Session = Depends(get_db),
):
    """Return all verses of a chapter with Amharic text."""
    book = resolve_book(db, slug)
    if not book:
        raise HTTPException(
            404,
            detail={"error_am": "መጽሐፉ አልተገኘም", "error_en": f"Book not found: {slug}"},
        )
    if chapter < 1 or chapter > book.total_chapters:
        raise HTTPException(
            400,
            detail={
                "error_am": "ምዕራፉ ከሚፈቀደው ክልል ውጪ ነው",
                "error_en": "Chapter out of range",
            },
        )

    trans = db.query(Translation).filter_by(code=translation).first()
    if not trans:
        raise HTTPException(
            404,
            detail={
                "error_am": "ትርጉሙ አልተገኘም",
                "error_en": f"Translation not found: {translation}",
            },
        )

    verses = (
        db.query(Verse)
        .filter_by(book_id=book.id, chapter=chapter, translation_id=trans.id)
        .order_by(Verse.verse_number)
        .all()
    )

    verse_out = []
    for v in verses:
        d = {
            "id": v.id,
            "book": book.slug,
            "book_name_am": book.name_am,
            "chapter": v.chapter,
            "verse_number": v.verse_number,
            "text_am": v.text_am,
            "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
            "chapter_ethiopic": to_ethiopic_numeral(v.chapter),
        }
        if with_counts:
            d["commentary_count"] = len(v.commentaries)
        verse_out.append(d)

    return {
        "book": _book_out(book),
        "chapter": chapter,
        "chapter_ethiopic": to_ethiopic_numeral(chapter),
        "translation": _translation_out(trans),
        "verses": verse_out,
    }


@router.get("/books/{slug}/outline", response_model=dict)
def get_book_outline(
    slug: str,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Chapter-by-chapter overview of a book."""
    book_obj = resolve_book(db, slug)
    if not book_obj:
        raise HTTPException(404, detail={"error_en": f"Book not found: {slug}"})

    trans = db.query(Translation).filter_by(code=translation).first()
    if not trans:
        raise HTTPException(
            404, detail={"error_en": f"Translation not found: {translation}"}
        )

    rows = db.execute(
        text("""
            SELECT v.chapter,
                   COUNT(DISTINCT v.id) AS verse_count,
                   COUNT(c.id)          AS commentary_count
            FROM verses v
            LEFT JOIN commentaries c ON c.verse_id = v.id
            WHERE v.book_id = :book_id AND v.translation_id = :trans_id
            GROUP BY v.chapter
            ORDER BY v.chapter
        """),
        {"book_id": book_obj.id, "trans_id": trans.id},
    ).fetchall()

    return {
        "book": _book_out(book_obj),
        "translation": _translation_out(trans),
        "chapters": [
            {
                "chapter": r.chapter,
                "chapter_ethiopic": to_ethiopic_numeral(r.chapter),
                "verse_count": r.verse_count,
                "commentary_count": r.commentary_count,
            }
            for r in rows
        ],
    }


@router.get("/verses/{verse_id}", response_model=VerseOut)
def get_verse(verse_id: int, db: Session = Depends(get_db)):
    """Fetch a verse by numeric ID."""
    v = db.get(Verse, verse_id)
    if not v:
        raise HTTPException(
            404, detail={"error_am": "ጥቅሱ አልተገኘም", "error_en": "Verse not found"}
        )
    return {
        "id": v.id,
        "book": v.book.slug,
        "book_name_am": v.book.name_am,
        "chapter": v.chapter,
        "verse_number": v.verse_number,
        "text_am": v.text_am,
        "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
        "commentary_count": len(v.commentaries),
    }


# ============================================================
# TIER 2 — GENERIC ROUTES WITH A LITERAL SUFFIX
# ============================================================


@router.get("/{book}/{chapter}/navigation", response_model=dict)
def get_chapter_navigation(
    book: str = Path(...),
    chapter: int = Path(..., ge=1),
    db: Session = Depends(get_db),
):
    """Prev / next chapter info, crossing book boundaries."""
    book_obj = resolve_book(db, book)
    if not book_obj:
        raise HTTPException(404, detail={"error_en": f"Book not found: {book}"})

    prev_chapter = chapter - 1 if chapter > 1 else None
    next_chapter = chapter + 1 if chapter < book_obj.total_chapters else None

    prev_book = next_book = None

    if prev_chapter is None:
        prev_book = (
            db.query(Book)
            .filter(
                Book.testament == book_obj.testament,
                Book.position < book_obj.position,
            )
            .order_by(Book.position.desc())
            .first()
        )
        if prev_book:
            prev_chapter = prev_book.total_chapters

    if next_chapter is None:
        next_book = (
            db.query(Book)
            .filter(
                Book.testament == book_obj.testament,
                Book.position > book_obj.position,
            )
            .order_by(Book.position)
            .first()
        )
        if next_book:
            next_chapter = 1

    return {
        "current": {"book_slug": book_obj.slug, "chapter": chapter},
        "previous": (
            {"book_slug": (prev_book or book_obj).slug, "chapter": prev_chapter}
            if prev_chapter
            else None
        ),
        "next": (
            {"book_slug": (next_book or book_obj).slug, "chapter": next_chapter}
            if next_chapter
            else None
        ),
    }


@router.get("/{book}/{chapter}/{verse}/context", response_model=dict)
def get_verse_context(
    book: str = Path(...),
    chapter: int = Path(..., ge=1),
    verse: int = Path(..., ge=1),
    before: int = Query(3, ge=0, le=20),
    after: int = Query(3, ge=0, le=20),
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Return a verse plus surrounding context."""
    book_obj = resolve_book(db, book)
    if not book_obj:
        raise HTTPException(404, detail={"error_en": f"Book not found: {book}"})

    trans = db.query(Translation).filter_by(code=translation).first()
    if not trans:
        raise HTTPException(
            404, detail={"error_en": f"Translation not found: {translation}"}
        )

    start = max(1, verse - before)
    end = verse + after

    verses = (
        db.query(Verse)
        .filter(
            Verse.book_id == book_obj.id,
            Verse.chapter == chapter,
            Verse.translation_id == trans.id,
            Verse.verse_number >= start,
            Verse.verse_number <= end,
        )
        .order_by(Verse.verse_number)
        .all()
    )

    return {
        "book": _book_out(book_obj),
        "chapter": chapter,
        "focus_verse": verse,
        "range": {"start": start, "end": end},
        "verses": [
            {
                "id": v.id,
                "verse_number": v.verse_number,
                "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
                "text_am": v.text_am,
                "is_focus": v.verse_number == verse,
            }
            for v in verses
        ],
    }


# ============================================================
# TIER 3 — TRULY GENERIC ROUTES (MUST BE LAST)
# ============================================================


@router.get("/{book}/{chapter}", response_model=ChapterOut)
def get_chapter_by_ref(
    book: str = Path(..., description="Book slug, abbreviation, or name (EN/AM)"),
    chapter: int = Path(..., ge=1),
    translation: str = Query("AMH1954"),
    with_counts: bool = True,
    db: Session = Depends(get_db),
):
    """Human-readable chapter lookup."""
    book_obj = resolve_book(db, book)
    if not book_obj:
        raise HTTPException(
            404,
            detail={
                "error_am": "መጽሐፉ አልተገኘም",
                "error_en": f"Book not found: {book}",
            },
        )
    return get_chapter(book_obj.slug, chapter, translation, with_counts, db)


@router.get("/{book}/{chapter}/{verse_spec}", response_model=dict)
def get_verses_by_ref(
    book: str = Path(...),
    chapter: int = Path(..., ge=1),
    verse_spec: str = Path(
        ..., description='Single "3", range "3-5", list "1,3,5", or mix "1-3,7"'
    ),
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Flexible verse retrieval."""
    book_obj = resolve_book(db, book)
    if not book_obj:
        raise HTTPException(
            404,
            detail={
                "error_am": "መጽሐፉ አልተገኘም",
                "error_en": f"Book not found: {book}",
            },
        )

    if chapter < 1 or chapter > book_obj.total_chapters:
        raise HTTPException(
            400,
            detail={
                "error_am": "ምዕራፉ ከሚፈቀደው ክልል ውጪ ነው",
                "error_en": "Chapter out of range",
            },
        )

    trans = db.query(Translation).filter_by(code=translation).first()
    if not trans:
        raise HTTPException(
            404,
            detail={
                "error_am": "ትርጉሙ አልተገኘም",
                "error_en": f"Translation not found: {translation}",
            },
        )

    try:
        wanted = parse_verse_spec(verse_spec)
    except ValueError:
        raise HTTPException(
            400,
            detail={
                "error_am": "የጥቅስ ቁጥር ልክ አይደለም",
                "error_en": f"Invalid verse spec: {verse_spec}",
            },
        )

    if not wanted:
        raise HTTPException(
            400,
            detail={
                "error_am": "ምንም ጥቅስ አልተጠየቀም",
                "error_en": "No verses requested",
            },
        )

    verses = (
        db.query(Verse)
        .filter(
            Verse.book_id == book_obj.id,
            Verse.chapter == chapter,
            Verse.translation_id == trans.id,
            Verse.verse_number.in_(wanted),
        )
        .order_by(Verse.verse_number)
        .all()
    )

    if not verses:
        raise HTTPException(
            404,
            detail={
                "error_am": "ጥቅሶቹ አልተገኙም",
                "error_en": "Verses not found",
            },
        )

    return {
        "book": _book_out(book_obj),
        "chapter": chapter,
        "translation": _translation_out(trans),
        "requested": wanted,
        "verses": [
            {
                "id": v.id,
                "book": book_obj.slug,
                "book_name_am": book_obj.name_am,
                "chapter": v.chapter,
                "verse_number": v.verse_number,
                "verse_number_ethiopic": to_ethiopic_numeral(v.verse_number),
                "text_am": v.text_am,
                "commentary_count": len(v.commentaries),
            }
            for v in verses
        ],
    }
