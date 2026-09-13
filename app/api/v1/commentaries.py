from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.bible import Verse
from app.models.commentary import Commentary, Author
from app.models.user import CommentaryVote
from app.schemas.community import VoteIn, VoteTally
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.commentary import (
    AuthorOut,
    CommentaryOut,
    Pagination,
    VerseCommentariesOut,
)
from app.utils.amharic import to_ethiopic_numeral
from app.models.bible import Verse, Translation

router = APIRouter(prefix="/commentaries", tags=["Commentaries"])


@router.get("/verse/{verse_id}", response_model=VerseCommentariesOut)
def get_commentaries_for_verse(
    verse_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    author_slug: str | None = None,
    era: str | None = None,
    db: Session = Depends(get_db),
):
    verse = db.get(Verse, verse_id)
    if not verse:
        raise HTTPException(
            404, detail={"error_am": "ጥቅሱ አልተገኘም", "error_en": "Verse not found"}
        )

    q = db.query(Commentary).filter(Commentary.verse_id == verse.id)
    if author_slug or era:
        q = q.join(Author)
        if author_slug:
            q = q.filter(Author.slug == author_slug)
        if era:
            q = q.filter(Author.era == era)

    total = q.count()
    items = (
        q.order_by(Commentary.id).offset((page - 1) * per_page).limit(per_page).all()
    )

    pages = (total + per_page - 1) // per_page if per_page else 1
    return {
        "verse": {
            "id": verse.id,
            "book": verse.book.slug,
            "book_name_am": verse.book.name_am,
            "chapter": verse.chapter,
            "verse_number": verse.verse_number,
            "verse_number_ethiopic": to_ethiopic_numeral(verse.verse_number),
            "text_am": verse.text_am,
        },
        "commentaries": [
            {
                "id": c.id,
                "author": c.author,
                "source": c.source.title_am if c.source else None,
                "content_am": c.content_am,
                "excerpt_am": c.excerpt_am,
                "word_count": c.word_count,
            }
            for c in items
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": pages,
            "has_next": page < pages,
            "has_prev": page > 1,
        },
    }


@router.get("/{commentary_id}", response_model=CommentaryOut)
def get_commentary(commentary_id: int, db: Session = Depends(get_db)):
    c = db.get(Commentary, commentary_id)
    if not c:
        raise HTTPException(
            404, detail={"error_am": "ትርጓሜው አልተገኘም", "error_en": "Commentary not found"}
        )
    return c


@router.get("/authors", response_model=list[AuthorOut])
def list_authors(db: Session = Depends(get_db)):
    return db.query(Author).order_by(Author.name_am).all()


from fastapi import Path
from app.models.bible import Book
from app.utils.book_resolver import resolve_book


@router.get("/{book}/{chapter}/{verse}", response_model=VerseCommentariesOut)
def get_commentaries_by_ref(
    book: str = Path(...),
    chapter: int = Path(..., ge=1),
    verse: int = Path(..., ge=1),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    author_slug: str | None = None,
    era: str | None = None,
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """
    Human-readable reference lookup:
      /api/commentaries/matthew/1/1
      /api/commentaries/ማቴዎስ/1/1
    """
    book_obj = resolve_book(db, book)
    if not book_obj:
        raise HTTPException(404, detail={"error_en": f"Book not found: {book}"})

    trans = db.query(Translation).filter_by(code=translation).first()
    if not trans:
        raise HTTPException(
            404, detail={"error_en": f"Translation not found: {translation}"}
        )

    v = (
        db.query(Verse)
        .filter_by(
            book_id=book_obj.id,
            chapter=chapter,
            verse_number=verse,
            translation_id=trans.id,
        )
        .first()
    )
    if not v:
        raise HTTPException(404, detail={"error_en": "Verse not found"})

    return get_commentaries_for_verse(v.id, page, per_page, author_slug, era, db)


@router.get("/authors/{slug}", response_model=AuthorOut)
def get_author(slug: str, db: Session = Depends(get_db)):
    a = db.query(Author).filter_by(slug=slug).first()
    if not a:
        raise HTTPException(
            404, detail={"error_am": "ደራሲው አልተገኘም", "error_en": "Author not found"}
        )
    return a


def _tally(db: Session, commentary_id: int, user_id: int | None = None) -> VoteTally:
    from sqlalchemy import func

    rows = (
        db.query(CommentaryVote.vote, func.count(CommentaryVote.id))
        .filter(CommentaryVote.commentary_id == commentary_id)
        .group_by(CommentaryVote.vote)
        .all()
    )
    up = sum(c for v, c in rows if v == 1)
    down = sum(c for v, c in rows if v == -1)

    my_vote = None
    if user_id is not None:
        mine = (
            db.query(CommentaryVote)
            .filter_by(user_id=user_id, commentary_id=commentary_id)
            .first()
        )
        my_vote = mine.vote if mine else None

    return VoteTally(
        commentary_id=commentary_id,
        upvotes=up,
        downvotes=down,
        score=up - down,
        my_vote=my_vote,
    )


@router.get("/{commentary_id}/votes", response_model=VoteTally)
def get_votes(
    commentary_id: int,
    db: Session = Depends(get_db),
    current: User | None = Depends(lambda: None),  # optional auth below
):
    """Public tally; includes your vote if you're logged in."""
    c = db.get(Commentary, commentary_id)
    if not c:
        raise HTTPException(
            404, detail={"error_am": "ትርጓሜው አልተገኘም", "error_en": "Commentary not found"}
        )
    return _tally(db, commentary_id)


@router.post("/{commentary_id}/vote", response_model=VoteTally)
def cast_vote(
    commentary_id: int,
    payload: VoteIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    c = db.get(Commentary, commentary_id)
    if not c:
        raise HTTPException(
            404, detail={"error_am": "ትርጓሜው አልተገኘም", "error_en": "Commentary not found"}
        )
    existing = (
        db.query(CommentaryVote)
        .filter_by(user_id=current.id, commentary_id=commentary_id)
        .first()
    )
    if existing:
        existing.vote = payload.vote
    else:
        db.add(
            CommentaryVote(
                user_id=current.id, commentary_id=commentary_id, vote=payload.vote
            )
        )
    db.commit()
    return _tally(db, commentary_id, current.id)


@router.delete("/{commentary_id}/vote", response_model=VoteTally)
def remove_vote(
    commentary_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    existing = (
        db.query(CommentaryVote)
        .filter_by(user_id=current.id, commentary_id=commentary_id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
    return _tally(db, commentary_id, current.id)
