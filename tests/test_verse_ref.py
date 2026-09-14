import pytest
from app.utils.verse_ref import parse_verse_spec


def test_single():
    assert parse_verse_spec("1") == [1]


def test_range():
    assert parse_verse_spec("1-5") == [1, 2, 3, 4, 5]


def test_list():
    assert parse_verse_spec("1,3,5") == [1, 3, 5]


def test_mixed():
    assert parse_verse_spec("1-3,7,10") == [1, 2, 3, 7, 10]


def test_reversed_range_normalizes():
    assert parse_verse_spec("5-1") == [1, 2, 3, 4, 5]


def test_duplicates_collapsed():
    assert parse_verse_spec("1,1,2,2,3") == [1, 2, 3]


def test_empty_returns_empty():
    assert parse_verse_spec("") == []


def test_max_verse_clips():
    assert parse_verse_spec("1-10", max_verse=3) == [1, 2, 3]


def test_whitespace_tolerated():
    assert parse_verse_spec(" 1 - 3 , 5 ") == [1, 2, 3, 5]


def test_invalid_raises():
    with pytest.raises(ValueError):
        parse_verse_spec("abc")
