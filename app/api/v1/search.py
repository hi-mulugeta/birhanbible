"""
Amharic-aware search across verses, commentaries, and authors.

Amharic has no PostgreSQL text-search config, so we use:
  - `simple` config (whitespace tokenization) for word-level matches
  - `pg_trgm` similarity for fuzzy/partial matches

Both indexes exist on the `verses` and `commentaries` tables (see the
initial migration).
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.utils.amharic import normalize_amharic, to_ethiopic_numeral
from app.schemas.envelope import PageResponse, paginate

router = APIRouter(prefix="/search", tags=["Search"])


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------


def _mark_highlights(snippet: str, terms: list[str]) -> str:
    """Wrap each matching Amharic term in <mark>...</mark>."""
    if not snippet or not terms:
        return snippet
    out = snippet
    # Longest first, so we don't match substrings incorrectly
    for term in sorted(terms, key=len, reverse=True):
        if not term:
            continue
        # case-insensitive for latin, exact for Ethiopic
        out = out.replace(term, f"<mark>{term}</mark>")
    return out


def _terms(q: str) -> list[str]:
    """Split a query into non-empty normalized terms."""
    norm = normalize_amharic(q)
    return [t for t in norm.split() if len(t) >= 2]


def _paged_verse_rows(rows: list[dict], page: int, per_page: int, total: int):
    return PageResponse[dict](
        data=rows,
        meta=paginate(page, per_page, total),
    )


# ------------------------------------------------------------
# Unified search (kept for backwards-compat)
# ------------------------------------------------------------


@router.get("", response_model=dict)
def search(
    q: str = Query(..., min_length=2),
    scope: str = Query("all", pattern="^(verses|commentaries|all)$"),
    mode: str = Query("both", pattern="^(fts|trigram|both)$"),
    limit: int = Query(20, ge=1, le=100),
    highlight: bool = Query(False, description="Wrap matches in <mark> tags"),
    db: Session = Depends(get_db),
):
    """Search across verses and commentaries (unified)."""
    normalized = normalize_amharic(q)
    terms = _terms(q)
    results = {"verses": [], "commentaries": []}

    # ---------- Verses ----------
    if scope in ("verses", "all"):
        if mode in ("fts", "both"):
            rows = db.execute(
                text("""
                SELECT v.id, v.book_id, v.chapter, v.verse_number, v.text_am,
                       b.slug AS book_slug, b.name_am AS book_name_am,
                       ts_rank(to_tsvector('simple', v.text_am),
                               plainto_tsquery('simple', :q)) AS rank
                FROM verses v
                JOIN books b ON b.id = v.book_id
                WHERE to_tsvector('simple', v.text_am)
                      @@ plainto_tsquery('simple', :q)
                ORDER BY rank DESC
                LIMIT :limit
            """),
                {"q": normalized, "limit": limit},
            ).fetchall()

        for r in rows:
            snippet = _mark_highlights(r.text_am, terms) if highlight else r.text_am
            results["verses"].append(
                {
                    "id": r.id,
                    "book_id": r.book_id,
                    "book_slug": r.book_slug,
                    "book_name_am": r.book_name_am,
                    "chapter": r.chapter,
                    "verse_number": r.verse_number,
                    "verse_number_ethiopic": to_ethiopic_numeral(r.verse_number),
                    "text_am": snippet,
                    "match": "fts",
                }
            )

        if mode in ("trigram", "both") and len(results["verses"]) < limit:
            rows = db.execute(
                text("""
                    SELECT id, book_id, chapter, verse_number, text_am,
                           similarity(text_am, :q) AS sim
                    FROM verses
                    WHERE text_am % :q
                    ORDER BY sim DESC
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit - len(results["verses"])},
            ).fetchall()
            for r in rows:
                snippet = _mark_highlights(r.text_am, terms) if highlight else r.text_am
                results["verses"].append(
                    {
                        "id": r.id,
                        "book_id": r.book_id,
                        "chapter": r.chapter,
                        "verse_number": r.verse_number,
                        "verse_number_ethiopic": to_ethiopic_numeral(r.verse_number),
                        "text_am": snippet,
                        "match": "trigram",
                    }
                )

        seen = set()
        results["verses"] = [
            v for v in results["verses"] if not (v["id"] in seen or seen.add(v["id"]))
        ]

    # ---------- Commentaries ----------
    if scope in ("commentaries", "all"):
        if mode in ("fts", "both"):
            rows = db.execute(
                text("""
                    SELECT c.id, c.verse_id, c.content_am, c.excerpt_am,
                           a.name_am AS author_name_am
                    FROM commentaries c
                    LEFT JOIN authors a ON a.id = c.author_id
                    WHERE to_tsvector('simple', c.content_am)
                          @@ plainto_tsquery('simple', :q)
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit},
            ).fetchall()
            for r in rows:
                snippet = r.excerpt_am or r.content_am[:300]
                if highlight:
                    snippet = _mark_highlights(snippet, terms)
                results["commentaries"].append(
                    {
                        "id": r.id,
                        "verse_id": r.verse_id,
                        "excerpt_am": snippet,
                        "author_name_am": r.author_name_am,
                        "match": "fts",
                    }
                )

        if mode in ("trigram", "both") and len(results["commentaries"]) < limit:
            rows = db.execute(
                text("""
                    SELECT c.id, c.verse_id, c.content_am, c.excerpt_am,
                           a.name_am AS author_name_am
                    FROM commentaries c
                    LEFT JOIN authors a ON a.id = c.author_id
                    WHERE c.content_am % :q
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit - len(results["commentaries"])},
            ).fetchall()
            for r in rows:
                snippet = r.excerpt_am or r.content_am[:300]
                if highlight:
                    snippet = _mark_highlights(snippet, terms)
                results["commentaries"].append(
                    {
                        "id": r.id,
                        "verse_id": r.verse_id,
                        "excerpt_am": snippet,
                        "author_name_am": r.author_name_am,
                        "match": "trigram",
                    }
                )

        seen = set()
        results["commentaries"] = [
            c
            for c in results["commentaries"]
            if not (c["id"] in seen or seen.add(c["id"]))
        ]

    return {"query": q, "normalized_query": normalized, "results": results}


# ------------------------------------------------------------
# Scoped: verses only
# ------------------------------------------------------------


@router.get("/verses", response_model=PageResponse[dict])
def search_verses(
    q: str = Query(..., min_length=2),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    testament: str | None = Query(None, pattern="^(OT|NT)$"),
    book: str | None = Query(None, description="Book slug to restrict"),
    translation: str = Query("AMH1954"),
    highlight: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Search verses only, paginated."""
    from app.utils.book_resolver import resolve_book
    from app.models.bible import Book, Translation

    normalized = normalize_amharic(q)
    terms = _terms(q)

    # Resolve filters
    book_id = None
    if book:
        b = resolve_book(db, book)
        if not b:
            return PageResponse[dict](data=[], meta=paginate(1, per_page, 0))
        book_id = b.id

    trans = db.query(Translation).filter_by(code=translation).first()
    trans_id = trans.id if trans else None

    # Build the query with filters
    where = ["to_tsvector('simple', v.text_am) @@ plainto_tsquery('simple', :q)"]
    params = {"q": normalized}
    if book_id:
        where.append("v.book_id = :book_id")
        params["book_id"] = book_id
    if trans_id:
        where.append("v.translation_id = :trans_id")
        params["trans_id"] = trans_id
    if testament:
        where.append("b.testament = :testament")
        params["testament"] = testament

    where_sql = " AND ".join(where)

    count_sql = f"""
        SELECT COUNT(*) FROM verses v
        JOIN books b ON b.id = v.book_id
        WHERE {where_sql}
    """
    total = db.execute(text(count_sql), params).scalar() or 0

    offset = (page - 1) * per_page
    params["limit"] = per_page
    params["offset"] = offset

    sql = f"""
        SELECT v.id, v.book_id, v.chapter, v.verse_number, v.text_am,
               b.slug AS book_slug, b.name_am AS book_name_am,
               ts_rank(to_tsvector('simple', v.text_am),
                       plainto_tsquery('simple', :q)) AS rank
        FROM verses v
        JOIN books b ON b.id = v.book_id
        WHERE {where_sql}
        ORDER BY rank DESC, v.book_id, v.chapter, v.verse_number
        LIMIT :limit OFFSET :offset
    """
    rows = db.execute(text(sql), params).fetchall()

    data = []
    for r in rows:
        snippet = _mark_highlights(r.text_am, terms) if highlight else r.text_am
        data.append(
            {
                "id": r.id,
                "book_slug": r.book_slug,
                "book_name_am": r.book_name_am,
                "chapter": r.chapter,
                "verse_number": r.verse_number,
                "verse_number_ethiopic": to_ethiopic_numeral(r.verse_number),
                "text_am": snippet,
            }
        )

    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))


# ------------------------------------------------------------
# Scoped: commentaries only
# ------------------------------------------------------------


@router.get("/commentaries", response_model=PageResponse[dict])
def search_commentaries(
    q: str = Query(..., min_length=2),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    author_slug: str | None = Query(None),
    era: str | None = Query(None),
    highlight: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Search commentaries only, paginated."""
    normalized = normalize_amharic(q)
    terms = _terms(q)

    where = ["to_tsvector('simple', c.content_am) @@ plainto_tsquery('simple', :q)"]
    params = {"q": normalized}
    if author_slug:
        where.append("a.slug = :author_slug")
        params["author_slug"] = author_slug
    if era:
        where.append("a.era = :era")
        params["era"] = era

    where_sql = " AND ".join(where)

    count_sql = f"""
        SELECT COUNT(*) FROM commentaries c
        LEFT JOIN authors a ON a.id = c.author_id
        WHERE {where_sql}
    """
    total = db.execute(text(count_sql), params).scalar() or 0

    params["limit"] = per_page
    params["offset"] = (page - 1) * per_page

    sql = f"""
        SELECT c.id, c.verse_id, c.content_am, c.excerpt_am,
               a.slug AS author_slug, a.name_am AS author_name_am,
               ts_rank(to_tsvector('simple', c.content_am),
                       plainto_tsquery('simple', :q)) AS rank
        FROM commentaries c
        LEFT JOIN authors a ON a.id = c.author_id
        WHERE {where_sql}
        ORDER BY rank DESC, c.id
        LIMIT :limit OFFSET :offset
    """
    rows = db.execute(text(sql), params).fetchall()

    data = []
    for r in rows:
        snippet = r.excerpt_am or r.content_am[:300]
        if highlight:
            snippet = _mark_highlights(snippet, terms)
        data.append(
            {
                "id": r.id,
                "verse_id": r.verse_id,
                "author_slug": r.author_slug,
                "author_name_am": r.author_name_am,
                "excerpt_am": snippet,
            }
        )

    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))


# ------------------------------------------------------------
# Scoped: authors only
# ------------------------------------------------------------


@router.get("/authors", response_model=PageResponse[dict])
def search_authors(
    q: str = Query(..., min_length=2),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Search authors by name (Amharic, English, or slug)."""
    like = f"%{q}%"
    base = (
        "FROM authors "
        "WHERE name_am ILIKE :like "
        "   OR name_en ILIKE :like "
        "   OR slug ILIKE :like"
    )
    total = db.execute(text(f"SELECT COUNT(*) {base}"), {"like": like}).scalar() or 0

    rows = db.execute(
        text(f"""
            SELECT id, slug, name_am, name_en, era,
                   birth_year, death_year, ethiopian_venerated
            {base}
            ORDER BY name_am
            LIMIT :limit OFFSET :offset
        """),
        {"like": like, "limit": per_page, "offset": (page - 1) * per_page},
    ).fetchall()

    data = [
        {
            "id": r.id,
            "slug": r.slug,
            "name_am": r.name_am,
            "name_en": r.name_en,
            "era": r.era,
            "birth_year": r.birth_year,
            "death_year": r.death_year,
            "ethiopian_venerated": r.ethiopian_venerated,
        }
        for r in rows
    ]
    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))


# ------------------------------------------------------------
# Autocomplete
# ------------------------------------------------------------


@router.get("/suggest", response_model=dict)
def suggest(
    q: str = Query(..., min_length=1, max_length=50),
    limit: int = Query(8, ge=1, le=20),
    db: Session = Depends(get_db),
):
    """
    Fast prefix/substring autocomplete across books, topics, tags, authors.
    Returns a merged list of suggestions with `type` to distinguish them.
    """
    like = f"%{q}%"
    out: list[dict] = []

    # Books (slug, name_am, name_en)
    rows = db.execute(
        text("""
            SELECT id, slug, name_am, name_en
            FROM books
            WHERE name_am ILIKE :like
               OR name_en ILIKE :like
               OR slug ILIKE :like
            ORDER BY position
            LIMIT :limit
        """),
        {"like": like, "limit": limit},
    ).fetchall()
    for r in rows:
        out.append(
            {
                "type": "book",
                "id": r.id,
                "slug": r.slug,
                "label_am": r.name_am,
                "label_en": r.name_en,
            }
        )

    # Topics
    rows = db.execute(
        text("""
            SELECT id, slug, name_am, name_en
            FROM topics
            WHERE name_am ILIKE :like OR name_en ILIKE :like OR slug ILIKE :like
            ORDER BY name_am
            LIMIT :limit
        """),
        {"like": like, "limit": limit},
    ).fetchall()
    for r in rows:
        out.append(
            {
                "type": "topic",
                "id": r.id,
                "slug": r.slug,
                "label_am": r.name_am,
                "label_en": r.name_en,
            }
        )

    # Tags
    rows = db.execute(
        text("""
            SELECT id, slug, name_am, name_en
            FROM tags
            WHERE name_am ILIKE :like OR name_en ILIKE :like OR slug ILIKE :like
            ORDER BY name_am
            LIMIT :limit
        """),
        {"like": like, "limit": limit},
    ).fetchall()
    for r in rows:
        out.append(
            {
                "type": "tag",
                "id": r.id,
                "slug": r.slug,
                "label_am": r.name_am,
                "label_en": r.name_en,
            }
        )

    # Authors
    rows = db.execute(
        text("""
            SELECT id, slug, name_am, name_en
            FROM authors
            WHERE name_am ILIKE :like OR name_en ILIKE :like OR slug ILIKE :like
            ORDER BY name_am
            LIMIT :limit
        """),
        {"like": like, "limit": limit},
    ).fetchall()
    for r in rows:
        out.append(
            {
                "type": "author",
                "id": r.id,
                "slug": r.slug,
                "label_am": r.name_am,
                "label_en": r.name_en,
            }
        )

    # Cap overall result
    return {"query": q, "suggestions": out[: limit * 2]}
