from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.bible import Book, Verse, Translation
from app.schemas.bible import BookOut, ChapterOut, VerseOut
from app.utils.amharic import to_ethiopic_numeral

router = APIRouter(prefix="/bible", tags=["Bible"])


@router.get("/books", response_model=dict)
def list_books(
    testament: str | None = Query(None, pattern="^(OT|NT)$"),
    include_deuterocanonical: bool = True,
    db: Session = Depends(get_db),
):
    """List all Bible books (with Amharic names)."""
    q = db.query(Book)
    if testament:
        q = q.filter(Book.testament == testament)
    if not include_deuterocanonical:
        q = q.filter(Book.is_deuterocanonical.is_(False))
    books = q.order_by(Book.testament.desc(), Book.position).all()

    return {
        "books": [
            {
                **BookOut.model_validate(b).model_dump(),
                "position_ethiopic": to_ethiopic_numeral(b.position),
            }
            for b in books
        ]
    }


@router.get("/books/{slug}", response_model=BookOut)
def get_book(slug: str, db: Session = Depends(get_db)):
    book = db.query(Book).filter_by(slug=slug).first()
    if not book:
        raise HTTPException(
            404, detail={"error_am": "መጽሐፉ አልተገኘም", "error_en": "Book not found"}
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
    book = db.query(Book).filter_by(slug=slug).first()
    if not book:
        raise HTTPException(
            404, detail={"error_am": "መጽሐፉ አልተገኘም", "error_en": "Book not found"}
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
            404, detail={"error_am": "ትርጉሙ አልተገኘም", "error_en": "Translation not found"}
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
        "book": book,
        "chapter": chapter,
        "chapter_ethiopic": to_ethiopic_numeral(chapter),
        "translation": trans,
        "verses": verse_out,
    }


@router.get("/verses/{verse_id}", response_model=VerseOut)
def get_verse(verse_id: int, db: Session = Depends(get_db)):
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
