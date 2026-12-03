import pytest

from inventory.service import add_item, total_value

ITEM = {"sku": "h1", "category": "tool", "price": "12.50", "stock": {"LA": 3, "NY": 1}, "note": "x"}


def test_add_item():
    assert add_item(ITEM)["sku"] == "h1"


def test_total_value():
    assert total_value(ITEM) == 50.0


def test_unknown_category_rejected():
    with pytest.raises(ValueError):
        add_item({**ITEM, "category": "food"})
