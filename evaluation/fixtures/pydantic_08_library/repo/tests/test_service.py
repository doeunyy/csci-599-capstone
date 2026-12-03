import json

import pytest

from library.service import catalog, import_row

BOOK = {"title": "Dune", "isbn": "97804", "copies": 2, "subjects": ["scifi"]}


def test_import_row():
    assert import_row(BOOK) == BOOK


def test_catalog():
    assert json.loads(catalog({"code": "A", "books": [BOOK]}))["books"][0]["title"] == "Dune"


def test_missing_title_rejected():
    with pytest.raises(ValueError):
        catalog({"code": "A", "books": [{"isbn": "1", "copies": 1}]})
