"""
Import Amharic Bible verses from JSON.

JSON format:
{
  "translation_code": "AMH1954",
  "books": [
    {"slug": "matthew",
     "chapters": [
       {"chapter": 1, "verses": [{"verse": 1, "text": "..."}, ...]}
     ]}
  ]
}

Run:  python -m scripts.import_bible_am data/amharic_bible_1954.json
"""

import json
import sys
from app.db.session import SessionLocal
from app.models.bible import Book, Verse, Translation
from app.utils.amharic import normalize_amharic


def import_bible(filepath: str, translation_code: str | None = None):
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    code = translation_code or data.get("translation_code", "AMH1954")
    db = SessionLocal()
    try:
        trans = db.query(Translation).filter_by(code=code).first()
        if not trans:
            print(f"❌ Translation '{code}' not found. Run seed_books first.")
            return

        total = 0
        for book_data in data.get("books", []):
            book = db.query(Book).filter_by(slug=book_data["slug"]).first()
            if not book:
                print(f"⚠️  Unknown book: {book_data['slug']}")
                continue
            for ch in book_data.get("chapters", []):
                chapter = ch["chapter"]
                for v in ch.get("verses", []):
                    existing = (
                        db.query(Verse)
                        .filter_by(
                            translation_id=trans.id,
                            book_id=book.id,
                            chapter=chapter,
                            verse_number=v["verse"],
                        )
                        .first()
                    )
                    if existing:
                        existing.text_am = v["text"]
                        existing.text_plain = normalize_amharic(v["text"])
                    else:
                        db.add(
                            Verse(
                                translation_id=trans.id,
                                book_id=book.id,
                                chapter=chapter,
                                verse_number=v["verse"],
                                text_am=v["text"],
                                text_plain=normalize_amharic(v["text"]),
                            )
                        )
                    total += 1
                    if total % 500 == 0:
                        db.commit()
        db.commit()
        print(f"✅ Imported/updated {total} verses")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.import_bible_am <path_to_json> [code]")
        sys.exit(1)
    code = sys.argv[2] if len(sys.argv) > 2 else None
    import_bible(sys.argv[1], code)
