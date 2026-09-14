"""
Author- and source-centric commentary endpoints.
Kept in a separate module so literal routes like `/authors` and `/sources`
don't collide with `/authors/{slug}` in the main commentaries router.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, distinct
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.bible import Verse, Translation
from app.models.commentary import Commentary, Author, CommentarySource
from app.schemas.envelope import PageResponse, paginate

router = APIRouter(prefix="/commentaries", tags=["Commentaries"])


# ---------- Authors ----------


@router.get("/authors", response_model=PageResponse[dict])
def list_authors_paginated(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    era: str | None = Query(None),
    ethiopian_venerated: bool | None = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Author)
    if era:
        q = q.filter(Author.era == era)
    if ethiopian_venerated is not None:
        q = q.filter(Author.ethiopian_venerated == ethiopian_venerated)

    total = q.count()
    items = (
        q.order_by(Author.name_am).offset((page - 1) * per_page).limit(per_page).all()
    )
    data = [
        {
            "id": a.id,
            "slug": a.slug,
            "name_am": a.name_am,
            "name_en": a.name_en,
            "era": a.era,
            "birth_year": a.birth_year,
            "death_year": a.death_year,
            "ethiopian_venerated": a.ethiopian_venerated,
        }
        for a in items
    ]
    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))


@router.get("/authors/{slug}", response_model=dict)
def get_author(slug: str, db: Session = Depends(get_db)):
    a = db.query(Author).filter_by(slug=slug).first()
    if not a:
        raise HTTPException(
            404,
            detail={"error_am": "ደራሲው አልተገኘም", "error_en": f"Author not found: {slug}"},
        )
    return {
        "id": a.id,
        "slug": a.slug,
        "name_am": a.name_am,
        "name_en": a.name_en,
        "name_original": a.name_original,
        "era": a.era,
        "birth_year": a.birth_year,
        "death_year": a.death_year,
        "bio_am": a.bio_am,
        "bio_en": a.bio_en,
        "image_url": a.image_url,
        "ethiopian_venerated": a.ethiopian_venerated,
    }


@router.get("/authors/{slug}/verses", response_model=PageResponse[dict])
def verses_commented_by_author(
    slug: str,
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=100),
    translation: str = Query("AMH1954"),
    db: Session = Depends(get_db),
):
    """Verses this author wrote commentaries on (deduped)."""
    a = db.query(Author).filter_by(slug=slug).first()
    if not a:
        raise HTTPException(
            404,
            detail={"error_am": "ደራሲው አልተገኘም", "error_en": f"Author not found: {slug}"},
        )

    tr = db.query(Translation).filter_by(code=translation).first()
    if not tr:
        raise HTTPException(
            404,
            detail={
                "error_am": "ትርጉሙ አልተገኘም",
                "error_en": f"Translation not found: {translation}",
            },
        )

    # Count distinct verses this author commented on
    total = (
        db.query(func.count(distinct(Verse.id)))
        .join(Commentary, Commentary.verse_id == Verse.id)
        .filter(Commentary.author_id == a.id, Verse.translation_id == tr.id)
        .scalar()
    ) or 0

    # One row per verse (GROUP BY deduplicates cleanly)
    verses = (
        db.query(Verse)
        .join(Commentary, Commentary.verse_id == Verse.id)
        .filter(Commentary.author_id == a.id, Verse.translation_id == tr.id)
        .group_by(Verse.id)
        .order_by(Verse.book_id, Verse.chapter, Verse.verse_number)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    data = [
        {
            "verse_id": v.id,
            "book_slug": v.book.slug,
            "book_name_am": v.book.name_am,
            "chapter": v.chapter,
            "verse_number": v.verse_number,
            "text_am": v.text_am,
        }
        for v in verses
    ]
    return PageResponse[dict](
        data=data,
        meta=paginate(page, per_page, total),
    )


@router.get("/authors/{slug}/works", response_model=list[dict])
def author_works(slug: str, db: Session = Depends(get_db)):
    a = db.query(Author).filter_by(slug=slug).first()
    if not a:
        raise HTTPException(
            404,
            detail={"error_am": "ደራሲው አልተገኘም", "error_en": f"Author not found: {slug}"},
        )

    rows = (
        db.query(
            CommentarySource,
            func.count(Commentary.id).label("commentary_count"),
        )
        .outerjoin(Commentary, Commentary.source_id == CommentarySource.id)
        .filter(CommentarySource.author_id == a.id)
        .group_by(CommentarySource.id)
        .order_by(CommentarySource.title_am)
        .all()
    )
    return [
        {
            "id": s.id,
            "title_am": s.title_am,
            "title_en": s.title_en,
            "source_type": s.source_type,
            "original_language": s.original_language,
            "commentary_count": count,
        }
        for s, count in rows
    ]


# ---------- Sources ----------


@router.get("/sources", response_model=PageResponse[dict])
def list_sources(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    source_type: str | None = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(CommentarySource)
    if source_type:
        q = q.filter(CommentarySource.source_type == source_type)

    total = q.count()
    items = (
        q.order_by(CommentarySource.title_am)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    data = [
        {
            "id": s.id,
            "title_am": s.title_am,
            "title_en": s.title_en,
            "author_id": s.author_id,
            "author_name_am": s.author.name_am if s.author else None,
            "source_type": s.source_type,
            "original_language": s.original_language,
            "translator_am": s.translator_am,
        }
        for s in items
    ]
    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))


@router.get("/sources/{source_id}", response_model=dict)
def get_source(source_id: int, db: Session = Depends(get_db)):
    s = db.get(CommentarySource, source_id)
    if not s:
        raise HTTPException(
            404, detail={"error_am": "ምንጩ አልተገኘም", "error_en": "Source not found"}
        )
    return {
        "id": s.id,
        "title_am": s.title_am,
        "title_en": s.title_en,
        "author_id": s.author_id,
        "author_name_am": s.author.name_am if s.author else None,
        "source_type": s.source_type,
        "original_language": s.original_language,
        "translator_am": s.translator_am,
        "publication_info": s.publication_info,
    }


@router.get("/sources/{source_id}/commentaries", response_model=PageResponse[dict])
def commentaries_from_source(
    source_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    s = db.get(CommentarySource, source_id)
    if not s:
        raise HTTPException(
            404, detail={"error_am": "ምንጩ አልተገኘም", "error_en": "Source not found"}
        )
    q = db.query(Commentary).filter(Commentary.source_id == source_id)
    total = q.count()
    items = (
        q.order_by(Commentary.id).offset((page - 1) * per_page).limit(per_page).all()
    )
    data = [
        {
            "id": c.id,
            "verse_id": c.verse_id,
            "excerpt_am": c.excerpt_am or c.content_am[:300],
            "word_count": c.word_count,
            "is_verified": c.is_verified,
        }
        for c in items
    ]
    return PageResponse[dict](data=data, meta=paginate(page, per_page, total))
