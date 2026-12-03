import hashlib
import hmac

import pytest

from shop.service import create_order, export_order


def order(**over):
    base = {"order_id": "H-1", "items": [{"sku": "ink", "quantity": 1, "unit_price": 5.0}], "coupon": "C"}
    base.update(over)
    return base


def test_alias_accepted_and_emitted():
    data = order()
    data["orderId"] = data.pop("order_id")
    assert create_order(data)["order"]["orderId"] == "H-1"


def test_field_name_input_still_emits_alias():
    assert "orderId" in create_order(order(order_id="H-2"))["order"]


def test_coupon_defaults_to_none():
    data = order()
    del data["coupon"]
    assert create_order(data)["order"]["coupon"] is None


def test_numeric_order_id_coerced():
    assert create_order(order(order_id=77))["order"]["orderId"] == "77"


def test_negative_fraction_truncates_toward_zero():
    result = create_order(order(items=[{"sku": "refund", "quantity": -1.5, "unit_price": 10}]))
    assert result["order"]["items"][0]["quantity"] == -1
    assert result["total"] == -10.0


def test_fractional_string_quantity_rejected():
    with pytest.raises(ValueError):
        create_order(order(items=[{"sku": "ink", "quantity": "2.5", "unit_price": 1}]))


def test_webhook_body_is_byte_identical():
    body = '{"orderId": "H-9", "items": [{"sku": "ink", "quantity": 4, "unit_price": 2.0}], "coupon": null}'
    result = export_order(order(order_id="H-9", items=[{"sku": "ink", "quantity": 4, "unit_price": 2}], coupon=None))
    assert result["body"] == body
    assert result["signature"] == hmac.new(b"demo-webhook-secret", body.encode(), hashlib.sha256).hexdigest()
