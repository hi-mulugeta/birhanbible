"""Small factory helpers for test fixtures."""

from app.models.bible import Translation, Book, Verse
from app.models.commentary import Author, CommentarySource, Commentary


def make_translation(db, code="TEST", name_am="የሙከራ", name_en="Test"):
    t = Translation(
        code=code, name_am=name_am, name_en=name_en, language="am", script="Ethiopic"
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def make_book(
    db,
    slug="matthew",
    name_am="ማቴዎስ",
    name_en="Matthew",
    testament="NT",
    position=1,
    total_chapters=28,
):
    b = Book(
        slug=slug,
        name_am=name_am,
        name_am_full=name_am,
        name_en=name_en,
        testament=testament,
        position=position,
        total_chapters=total_chapters,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return b


def make_verse(
    db, translation, book, chapter=1, verse_number=1, text_am="የኢየሱስ ክርስቶስ የዳዊት ልጅ።"
):
    v = Verse(
        translation_id=translation.id,
        book_id=book.id,
        chapter=chapter,
        verse_number=verse_number,
        text_am=text_am,
        text_plain=text_am,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return v


def make_author(db, slug="john-chrysostom", name_am="ቅዱስ ዮሐንስ አፈወርቅ"):
    a = Author(slug=slug, name_am=name_am, name_en="St. John Chrysostom", era="Nicene")
    db.add(a)
    db.commit()
    db.refresh(a)
    return a
