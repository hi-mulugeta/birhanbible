"""
Import Amharic commentaries (catena).

Run:  python -m scripts.import_catena_am data/amharic_catena.json
"""

import json
import sys
from app.db.session import SessionLocal
from app.models.bible import Book, Verse, Translation
from app.models.commentary import Author, CommentarySource, Commentary


def import_catena(filepath: str, translation_code: str = "AMH1954"):
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    db = SessionLocal()
    try:
        trans = db.query(Translation).filter_by(code=translation_code).first()
        if not trans:
            print(f"❌ Translation '{translation_code}' not found.")
            return

        # Authors
        author_map = {}
        for a in data.get("authors", []):
            author = db.query(Author).filter_by(slug=a["slug"]).first()
            if not author:
                author = Author(slug=a["slug"])
                db.add(author)
            for k in (
                "name_am",
                "name_en",
                "name_original",
                "era",
                "birth_year",
                "death_year",
                "bio_am",
                "bio_en",
                "image_url",
                "ethiopian_venerated",
            ):
                if k in a:
                    setattr(author, k, a[k])
            db.flush()
            author_map[a["slug"]] = author
        db.commit()
        print(f"✅ Authors: {len(author_map)}")

        # Sources
        source_map = {}
        for s in data.get("sources", []):
            author = author_map.get(s.get("author_slug"))
            src = CommentarySource(
                title_am=s["title_am"],
                title_en=s.get("title_en"),
                author_id=author.id if author else None,
                source_type=s.get("source_type"),
                original_language=s.get("original_language"),
                translator_am=s.get("translator_am"),
                publication_info=s.get("publication_info"),
            )
            db.add(src)
            db.flush()
            source_map[s["id"]] = src
        db.commit()
        print(f"✅ Sources: {len(source_map)}")

        # Commentaries
        total, skipped = 0, 0
        for c in data.get("commentaries", []):
            book = db.query(Book).filter_by(slug=c["book_slug"]).first()
            if not book:
                skipped += 1
                continue
            verse = (
                db.query(Verse)
                .filter_by(
                    translation_id=trans.id,
                    book_id=book.id,
                    chapter=c["chapter"],
                    verse_number=c["verse"],
                )
                .first()
            )
            if not verse:
                skipped += 1
                continue
            author = author_map.get(c.get("author_slug"))
            src = source_map.get(c.get("source_id"))
            db.add(
                Commentary(
                    verse_id=verse.id,
                    author_id=author.id if author else None,
                    source_id=src.id if src else None,
                    content_am=c["content_am"],
                    excerpt_am=c.get("excerpt_am") or c["content_am"][:300],
                    word_count=len(c["content_am"].split()),
                )
            )
            total += 1
            if total % 500 == 0:
                db.commit()
        db.commit()
        print(f"✅ Commentaries: {total} (skipped {skipped})")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.import_catena_am <json> [code]")
        sys.exit(1)
    code = sys.argv[2] if len(sys.argv) > 2 else "AMH1954"
    import_catena(sys.argv[1], code)
