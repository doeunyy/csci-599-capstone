import json

import pytest

from shop.service import create_order, export_order

ORDER = {
    "order_id": "A-1",
    "items": [{"sku": "pen", "quantity": 2, "unit_price": 1.5}],
    "coupon": "WELCOME",
}


def test_total():
    assert create_order(ORDER)["total"] == 3.0


def test_export_is_signed_json():
    result = export_order(ORDER)
    assert json.loads(result["body"])["items"][0]["sku"] == "pen"
    assert len(result["signature"]) == 64


def test_missing_items_rejected():
    with pytest.raises(ValueError):
        create_order({"order_id": "A-2", "coupon": None})
