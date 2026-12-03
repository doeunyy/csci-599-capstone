import pytest

from library.service import catalog, import_row, same_book


def book(**over):
    return {"title": "Kim", "isbn": "77", "copies": 1, "subjects": ["x"], **over}


def test_numeric_isbn_coerced():
    assert import_row(book(isbn=9780141))["isbn"] == "9780141"


def test_catalog_text_is_byte_identical():
    assert catalog({"code": "Z", "books": [book(subjects=None)]}) == (
        '{"code": "Z", "books": [{"title": "Kim", "isbn": "77", "copies": 1}]}')


def test_fractional_copies_truncate():
    assert import_row(book(copies=3.8))["copies"] == 3


# No example in the recorded inputs.
def test_unseen_overlong_title_rejected():
    with pytest.raises(ValueError):
        import_row(book(title="x" * 41))


def test_unseen_equality_with_stored_dict():
    assert same_book(book(), book()) is True
