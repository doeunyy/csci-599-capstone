from catering.service import create_order_quote, update_dietary_requirements

def test_create_order_quote_basic():
    raw = {
        "order_id": "ORD-101",
        "customer_name": "Acme Corp",
        "contact_number": "555-1234",
        "items": [
            {"item_name": "Gourmet Sandwich Platter", "quantity": 2, "unit_price": 45.0}
        ],
        "delivery_fee": 15.0
    }
    res = create_order_quote(raw)
    assert res["order_id"] == "ORD-101"
    assert res["subtotal"] == 90.0
    assert res["total_due"] == 105.0

def test_update_dietary_requirements_simple():
    raw = {"vegetarian": True, "gluten_free": False}
    res = update_dietary_requirements(raw)
    assert res["vegetarian"] is True
    assert res["gluten_free"] is False

def test_create_order_quote_discount():
    raw = {
        "order_id": "ORD-102",
        "customer_name": "Beta LLC",
        "contact_number": "555-5678",
        "items": [
            {"item_name": "Fruit Basket", "quantity": 1, "unit_price": 100.0}
        ],
        "discount_pct": 10,
        "delivery_fee": 5.0
    }
    res = create_order_quote(raw)
    assert res["total_due"] == 95.0
