from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.utils.amharic import normalize_amharic

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("", response_model=dict)
def search(
    q: str = Query(..., min_length=2),
    scope: str = Query("all", pattern="^(verses|commentaries|all)$"),
    mode: str = Query("both", pattern="^(fts|trigram|both)$"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Amharic-aware search across verses and commentaries."""
    normalized = normalize_amharic(q)
    results = {"verses": [], "commentaries": []}

    if scope in ("verses", "all"):
        if mode in ("fts", "both"):
            rows = db.execute(
                text("""
                    SELECT id, book_id, chapter, verse_number, text_am,
                           ts_rank(to_tsvector('simple', text_am),
                                   plainto_tsquery('simple', :q)) AS rank
                    FROM verses
                    WHERE to_tsvector('simple', text_am) @@ plainto_tsquery('simple', :q)
                    ORDER BY rank DESC
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit},
            ).fetchall()
            results["verses"].extend([dict(r._mapping, match="fts") for r in rows])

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
            results["verses"].extend([dict(r._mapping, match="trigram") for r in rows])

        # Dedupe
        seen = set()
        results["verses"] = [
            v for v in results["verses"] if not (v["id"] in seen or seen.add(v["id"]))
        ]

    if scope in ("commentaries", "all"):
        if mode in ("fts", "both"):
            rows = db.execute(
                text("""
                    SELECT c.id, c.verse_id, c.excerpt_am,
                           a.name_am AS author_name_am
                    FROM commentaries c
                    LEFT JOIN authors a ON a.id = c.author_id
                    WHERE to_tsvector('simple', c.content_am)
                          @@ plainto_tsquery('simple', :q)
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit},
            ).fetchall()
            results["commentaries"].extend(
                [dict(r._mapping, match="fts") for r in rows]
            )

        if mode in ("trigram", "both") and len(results["commentaries"]) < limit:
            rows = db.execute(
                text("""
                    SELECT c.id, c.verse_id, c.excerpt_am,
                           a.name_am AS author_name_am
                    FROM commentaries c
                    LEFT JOIN authors a ON a.id = c.author_id
                    WHERE c.content_am % :q
                    LIMIT :limit
                """),
                {"q": normalized, "limit": limit - len(results["commentaries"])},
            ).fetchall()
            results["commentaries"].extend(
                [dict(r._mapping, match="trigram") for r in rows]
            )

        seen = set()
        results["commentaries"] = [
            c
            for c in results["commentaries"]
            if not (c["id"] in seen or seen.add(c["id"]))
        ]

    return {"query": q, "normalized_query": normalized, "results": results}
