from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Book, Verse
from app.schemas.bible import BookOut
from app.schemas.admin import BookCreate, BookUpdate, DeleteResult
from app.core.deps import require_admin
from app.api.v1.admin._helpers import err, get_or_404, duplicate_check
from app.utils.amharic import to_ethiopic_numeral

router = APIRouter(prefix="/books", tags=["Admin · Books"])


def _book_out(book: Book) -> dict:
    return {
        **BookOut.model_validate(book).model_dump(),
        "position_ethiopic": to_ethiopic_numeral(book.position),
    }


@router.post(
    "", response_model=BookOut, status_code=201, dependencies=[Depends(require_admin)]
)
def create_book(payload: BookCreate, db: Session = Depends(get_db)):
    """Create a new book. Admin only."""
    duplicate_check(
        db,
        Book,
        "slug",
        payload.slug,
        "ይህ slug አስቀድሞ አለ",
        f"Book slug '{payload.slug}' already exists",
    )
    b = Book(**payload.model_dump())
    db.add(b)
    db.commit()
    db.refresh(b)
    return _book_out(b)


@router.patch(
    "/{book_id}", response_model=BookOut, dependencies=[Depends(require_admin)]
)
def update_book(book_id: int, payload: BookUpdate, db: Session = Depends(get_db)):
    """Update a book. Admin only."""
    b = get_or_404(db, Book, book_id, "መጽሐፉ አልተገኘም", "Book not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(b, k, v)

    db.commit()
    db.refresh(b)
    return _book_out(b)


@router.delete(
    "/{book_id}", response_model=DeleteResult, dependencies=[Depends(require_admin)]
)
def delete_book(
    book_id: int, force: bool = Query(False), db: Session = Depends(get_db)
):
    """
    Delete a book. Admin only.
    If the book has verses, requires ?force=true.
    """
    b = get_or_404(db, Book, book_id, "መጽሐፉ አልተገኘም", "Book not found")

    in_use = db.query(Verse).filter(Verse.book_id == book_id).count()
    if in_use and not force:
        raise err(
            409,
            f"ይህ መጽሐፍ {in_use} ጥቅሶች አሉት። ለመሰረዝ ?force=true ይጠቀሙ",
            f"Book has {in_use} verses. Use ?force=true to delete anyway",
        )

    if in_use:
        db.query(Verse).filter(Verse.book_id == book_id).delete(
            synchronize_session=False
        )

    db.delete(b)
    db.commit()
    return DeleteResult(deleted=True, id=book_id)
