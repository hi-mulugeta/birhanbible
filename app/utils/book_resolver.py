"""
Resolve a user-supplied book identifier (slug, abbreviation, name in EN/AM)
into a Book row. Uses exact matching first, then fuzzy fallback.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.models.bible import Book


def resolve_book(db: Session, identifier: str) -> Book | None:
    """
    Try, in order:
      1. exact match on slug
      2. exact match on abbreviation_am
      3. exact match on name_am
      4. exact match on name_en (case-insensitive)
      5. trigram similarity fallback
    """
    if not identifier:
        return None

    ident = identifier.strip()
    ident_lower = ident.lower()

    # 1. slug
    book = db.query(Book).filter(Book.slug == ident_lower).first()
    if book:
        return book

    # 2. Amharic abbreviation
    book = db.query(Book).filter(Book.abbreviation_am == ident).first()
    if book:
        return book

    # 3. Amharic full name
    book = db.query(Book).filter(Book.name_am == ident).first()
    if book:
        return book

    # 4. English name (case-insensitive)
    book = db.query(Book).filter(Book.name_en.ilike(ident)).first()
    if book:
        return book

    # 5. Fuzzy fallback via pg_trgm
    row = db.execute(
        text("""
            SELECT id,
                   GREATEST(
                       similarity(name_en, :ident),
                       similarity(name_am, :ident),
                       similarity(slug,    :ident)
                   ) AS score
            FROM books
            WHERE
                name_en % :ident OR
                name_am % :ident OR
                slug    % :ident
            ORDER BY score DESC
            LIMIT 1
        """),
        {"ident": ident},
    ).first()

    if row and row.score >= 0.4:
        return db.get(Book, row.id)

    return None
