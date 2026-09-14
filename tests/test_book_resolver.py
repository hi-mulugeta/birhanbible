import pytest

from app.utils.book_resolver import resolve_book
from tests.factories import make_book, make_translation


@pytest.fixture
def seeded_book(db_session):
    make_translation(db_session, code="TEST")
    return make_book(db_session, slug="matthew", name_am="ማቴዎስ", name_en="Matthew")


def test_resolve_by_slug(db_session, seeded_book):
    assert resolve_book(db_session, "matthew").id == seeded_book.id


def test_resolve_by_amharic_name(db_session, seeded_book):
    assert resolve_book(db_session, "ማቴዎስ").id == seeded_book.id


def test_resolve_by_english_name(db_session, seeded_book):
    assert resolve_book(db_session, "Matthew").id == seeded_book.id


def test_resolve_case_insensitive(db_session, seeded_book):
    assert resolve_book(db_session, "MATTHEW").id == seeded_book.id


def test_resolve_unknown_returns_none(db_session, seeded_book):
    assert resolve_book(db_session, "zzzzzzz") is None


def test_resolve_empty_returns_none(db_session, seeded_book):
    assert resolve_book(db_session, "") is None
