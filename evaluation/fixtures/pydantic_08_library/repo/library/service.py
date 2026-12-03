from types import SimpleNamespace

from library.models import Book, Shelf


def import_row(row):
    """Load a book from a database row object."""
    return Book.from_orm(SimpleNamespace(**row)).dict()


def catalog(payload):
    """Text export used by the nightly sync."""
    return Shelf.parse_obj(payload).json(exclude_none=True)


def same_book(a, b):
    return Book.parse_obj(a) == Book.parse_obj(b).dict()
