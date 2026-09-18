"""
Amharic-aware search across verses, commentaries, and authors.

Three modes are supported:

- `fts`       — Postgres full-text using the `simple` config
- `trigram`   — pg_trgm similarity (fuzzy, handles typos)
- `both`      — fts first, trigram as a supplement
- `advanced`  — parses AND / OR / NOT / "phrase" / A <n> B operators

Amharic has no PostgreSQL text-search config, so `simple` (whitespace
tokenization) is used throughout. It preserves token order, which is
enough to make phrase and proximity search work.
"""

import re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.utils.amharic import normalize_amharic, to_ethiopic_numeral

router = APIRouter(prefix="/search", tags=["Search"])


# ============================================================
# Helpers
# ============================================================
def _mark_highlights(snippet: str, terms: list[str]) -> str:
    """Wrap each matching Amharic term in <mark>...</mark>."""
    if not snippet or not terms:
        return snippet
    out = snippet
    for term in sorted(terms, key=len, reverse=True):
        if not term:
            continue
        out = out.replace(term, f"<mark>{term}</mark>")
    return out


def _terms(q: str) -> list[str]:
    """Split a query into non-empty normalized terms (>=2 chars)."""
    norm = normalize_amharic(q)
    return [t for t in norm.split() if len(t) >= 2]


def _err(status: int, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error_am": am, "error_en": en},
    )


# ============================================================
# Advanced search parser
# ============================================================
class AdvancedQueryError(Exception):
    """Raised when an advanced query is malformed."""


# Matches quoted phrases: "..." (non-greedy, no nested quotes)
_PHRASE_RE = re.compile(r'"([^"]+)"')

# Matches proximity: "term <n> term". We walk these before tokenizing.
# n can be 1-20.
_PROXIMITY_RE = re.compile(r"(\S+)\s*<(\d{1,2})>\s*(\S+)")

# Reserved operator keywords, case-insensitive
_OPERATORS = {"and", "or", "not"}


def _tokenize_advanced(query: str) -> list[dict]:
    """
    Turn a raw advanced query into a list of tokens.

    Each token is one of:
      {"type": "term", "value": "..."}
      {"type": "phrase", "value": "..."}      — value is the phrase body
      {"type": "proximity", "a": "...", "b": "...", "distance": N}
      {"type": "op", "value": "AND"|"OR"|"NOT"}

    Handles:
      - "phrase with spaces"
      - term <3> term  (proximity)
      - AND / OR / NOT (operators)
      - leading '-' before a term (treated as NOT)
    """
    tokens: list[dict] = []
    remaining = query.strip()

    # We consume proximity and phrases from the string, replacing them
    # with placeholders so we can tokenize the rest by whitespace.

    placeholders: dict[str, dict] = {}
    counter = 0

    def _add_placeholder(token: dict) -> str:
        nonlocal counter
        key = f"\u0001PH{counter}\u0001"
        counter += 1
        placeholders[key] = token
        return key

    # 1. Extract proximity patterns first (they contain spaces)
    def _prox_repl(match: re.Match) -> str:
        a, dist, b = match.group(1), int(match.group(2)), match.group(3)
        if dist < 1 or dist > 20:
            raise AdvancedQueryError(f"Proximity distance must be 1–20, got {dist}")
        # Skip if a or b are already placeholder-like
        if a.startswith("\u0001") or b.startswith("\u0001"):
            return match.group(0)
        return _add_placeholder({"type": "proximity", "a": a, "b": b, "distance": dist})

    remaining = _PROXIMITY_RE.sub(_prox_repl, remaining)

    # 2. Extract quoted phrases
    def _phrase_repl(match: re.Match) -> str:
        body = match.group(1).strip()
        if not body:
            raise AdvancedQueryError("Empty phrase")
        return _add_placeholder({"type": "phrase", "value": body})

    remaining = _PHRASE_RE.sub(_phrase_repl, remaining)

    # 3. Tokenize the rest by whitespace
    for raw in remaining.split():
        raw = raw.strip()
        if not raw:
            continue

        # Placeholder?
        if raw.startswith("\u0001") and raw.endswith("\u0001"):
            tok = placeholders.get(raw)
            if tok:
                tokens.append(tok)
            continue

        # Operator?
        low = raw.lower()
        if low in _OPERATORS:
            tokens.append({"type": "op", "value": low.upper()})
            continue

        # Leading "-" means NOT
        if raw.startswith("-") and len(raw) > 1:
            tokens.append({"type": "op", "value": "NOT"})
            tokens.append({"type": "term", "value": raw[1:]})
            continue

        tokens.append({"type": "term", "value": raw})

    return tokens


def _terms_from_tokens(tokens: list[dict]) -> list[str]:
    """Extract every literal term/phrase/proximity word for highlighting."""
    out: list[str] = []
    for t in tokens:
        if t["type"] == "term":
            out.append(t["value"])
        elif t["type"] == "phrase":
            out.append(t["value"])
        elif t["type"] == "proximity":
            out.append(t["a"])
            out.append(t["b"])
    return [x for x in out if len(x) >= 2]


def _build_tsquery(tokens: list[dict]) -> str:
    """
    Convert tokens into a Postgres `to_tsquery('simple', ...)` string.

    Rules:
      - Adjacent terms/phrases become AND-joined.
      - 'A B'              → 'A & B'
      - 'A OR B'           → 'A | B'
      - 'A NOT B'          → 'A & !B'
      - 'NOT A'            → '!A' (leading)
      - '"a b"'            → 'a <-> b'  (phrase, using proximity chains)
      - 'a <3> b'          → 'a <3> b'  (explicit proximity)

    Note: `simple` config keeps all characters intact, so Amharic terms
    pass through cleanly. We only strip characters that would break
    tsquery syntax ( `'`, `:`, `&`, `|`, `!`, `(`, `)` ).
    """

    def _clean(s: str) -> str:
        return re.sub(r"[':&|!()]", "", s).strip()

    def _render(tok: dict) -> str:
        if tok["type"] == "term":
            cleaned = _clean(tok["value"])
            if not cleaned:
                raise AdvancedQueryError("Empty search term")
            return cleaned
        if tok["type"] == "phrase":
            words = [_clean(w) for w in tok["value"].split() if _clean(w)]
            if not words:
                raise AdvancedQueryError("Empty phrase")
            if len(words) == 1:
                return words[0]
            return " <-> ".join(words)
        if tok["type"] == "proximity":
            a, b = _clean(tok["a"]), _clean(tok["b"])
            if not a or not b:
                raise AdvancedQueryError("Empty proximity term")
            return f"{a} <{tok['distance']}> {b}"
        raise AdvancedQueryError(f"Unknown token type: {tok['type']}")

    parts: list[str] = []
    pending_op: str | None = None  # holds AND / OR / NOT between parts

    for tok in tokens:
        if tok["type"] == "op":
            pending_op = tok["value"]
            continue

        rendered = _render(tok)

        if not parts:
            # First part — if it's preceded by NOT, prepend !
            if pending_op == "NOT":
                parts.append(f"!{rendered}")
            else:
                parts.append(rendered)
            pending_op = None
            continue

        # Join with the pending operator, defaulting to AND
        op = pending_op or "AND"
        if op == "AND":
            parts.append(f"& {rendered}")
        elif op == "OR":
            parts.append(f"| {rendered}")
        elif op == "NOT":
            parts.append(f"& !{rendered}")
        else:
            raise AdvancedQueryError(f"Unexpected operator: {op}")
        pending_op = None

    if pending_op is not None:
        raise AdvancedQueryError("Query ends with a dangling operator")

    return " ".join(parts)


# ============================================================
# Unified search entrypoint
# ============================================================
@router.get("", response_model=dict)
def search(
    q: str = Query(..., min_length=2),
    scope: str = Query("all", pattern="^(verses|commentaries|all)$"),
    mode: str = Query("both", pattern="^(fts|trigram|both|advanced)$"),
    limit: int = Query(20, ge=1, le=100),
    highlight: bool = Query(False, description="Wrap matches in <mark> tags"),
    db: Session = Depends(get_db),
):
    """Search across verses and commentaries (unified)."""
    normalized = normalize_amharic(q)
    terms = _terms(q)
    results = {"verses": [], "commentaries": []}

    # ============================================================
    # Advanced mode — parse operators, run a single tsquery
    # ============================================================
    if mode == "advanced":
        try:
            tokens = _tokenize_advanced(q)
        except AdvancedQueryError as e:
            raise _err(400, "የፍለጋ አገላለጹ ልክ አይደለም", str(e))

        if not tokens:
            raise _err(400, "የፍለጋ ቃል ያስፈልጋል", "Empty advanced query")

        try:
            tsquery_str = _build_tsquery(tokens)
        except AdvancedQueryError as e:
            raise _err(400, "የፍለጋ አገላለጹ ልክ አይደለም", str(e))

        # Extract literal terms for highlighting
        hl_terms = _terms_from_tokens(tokens)

        # ---------- Verses ----------
        if scope in ("verses", "all"):
            rows = db.execute(
                text("""
                    SELECT id, book_id, chapter, verse_number, text_am,
                           ts_rank(
                               to_tsvector('simple', text_am),
                               to_tsquery('simple', :tsq)
                           ) AS rank
                    FROM verses
                    WHERE to_tsvector('simple', text_am) @@ to_tsquery('simple', :tsq)
                    ORDER BY rank DESC
                    LIMIT :limit
                """),
                {"tsq": tsquery_str, "limit": limit},
            ).fetchall()

            for r in rows:
                snippet = (
                    _mark_highlights(r.text_am, hl_terms) if highlight else r.text_am
                )
                results["verses"].append(
                    {
                        "id": r.id,
                        "book_id": r.book_id,
                        "chapter": r.chapter,
                        "verse_number": r.verse_number,
                        "verse_number_ethiopic": to_ethiopic_numeral(r.verse_number),
                        "text_am": snippet,
                        "match": "advanced",
                    }
                )

        # ---------- Commentaries ----------
        if scope in ("commentaries", "all"):
            rows = db.execute(
                text("""
                    SELECT c.id, c.verse_id, c.content_am, c.excerpt_am,
                           a.name_am AS author_name_am,
                           ts_rank(
                               to_tsvector('simple', c.content_am),
                               to_tsquery('simple', :tsq)
                           ) AS rank
                    FROM commentaries c
                    LEFT JOIN authors a ON a.id = c.author_id
                    WHERE to_tsvector('simple', c.content_am) @@ to_tsquery('simple', :tsq)
                    ORDER BY rank DESC
                    LIMIT :limit
                """),
                {"tsq": tsquery_str, "limit": limit},
            ).fetchall()

            for r in rows:
                snippet = r.excerpt_am or r.content_am[:300]
                if highlight:
                    snippet = _mark_highlights(snippet, hl_terms)
                results["commentaries"].append(
                    {
                        "id": r.id,
                        "verse_id": r.verse_id,
                        "excerpt_am": snippet,
                        "author_name_am": r.author_name_am,
                        "match": "advanced",
                    }
                )

        # If advanced yielded nothing, run a trigram fallback
        advanced_empty = (
            len(results["verses"]) == 0 and len(results["commentaries"]) == 0
        )
        if advanced_empty:
            # Fall back to trigram on the raw query
            if scope in ("verses", "all"):
                rows = db.execute(
                    text("""
                        SELECT id, book_id, chapter, verse_number, text_am,
                               similarity(text_am, :q) AS sim
                        FROM verses
                        WHERE text_am % :q
                        ORDER BY sim DESC
                        LIMIT :limit
                    """),
                    {"q": normalized, "limit": limit},
                ).fetchall()
                for r in rows:
                    snippet = (
                        _mark_highlights(r.text_am, terms) if highlight else r.text_am
                    )
                    results["verses"].append(
                        {
                            "id": r.id,
                            "book_id": r.book_id,
                            "chapter": r.chapter,
                            "verse_number": r.verse_number,
                            "verse_number_ethiopic": to_ethiopic_numeral(
                                r.verse_number
                            ),
                            "text_am": snippet,
                            "match": "trigram_fallback",
                        }
                    )

            if scope in ("commentaries", "all"):
                rows = db.execute(
                    text("""
                        SELECT c.id, c.verse_id, c.content_am, c.excerpt_am,
                               a.name_am AS author_name_am
                        FROM commentaries c
                        LEFT JOIN authors a ON a.id = c.author_id
                        WHERE c.content_am % :q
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
                            "match": "trigram_fallback",
                        }
                    )

        return {
            "query": q,
            "normalized_query": normalized,
            "mode": "advanced",
            "tsquery": tsquery_str,
            "results": results,
        }

    # ============================================================
    # Legacy modes — fts / trigram / both (unchanged)
    # ============================================================
    # ---------- Verses ----------
    if scope in ("verses", "all"):
        if mode in ("fts", "both"):
            rows = db.execute(
                text("""
                    SELECT id, book_id, chapter, verse_number, text_am,
                           ts_rank(
                               to_tsvector('simple', text_am),
                               plainto_tsquery('simple', :q)
                           ) AS rank
                    FROM verses
                    WHERE to_tsvector('simple', text_am)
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

    return {
        "query": q,
        "normalized_query": normalized,
        "mode": mode,
        "results": results,
    }
