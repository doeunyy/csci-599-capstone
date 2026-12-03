from inventory.service import add_item, price_label, total_value


def item(**over):
    return {"sku": "s", "category": "tool", "price": "3.30", "stock": {"LA": 1}, "note": None, **over}


def test_price_is_a_json_number():
    assert add_item(item(price="3.30"))["price"] == 3.3


def test_large_whole_price_is_an_integer():
    assert add_item(item(price="1500"))["price"] == 1500


def test_numeric_sku_coerced():
    assert add_item(item(sku=555))["sku"] == "555"


def test_fractional_stock_truncates():
    assert total_value(item(price=2, stock={"LA": 3.9})) == 6.0


def test_note_defaults_to_none():
    data = item()
    del data["note"]
    assert add_item(data)["note"] is None


def test_numeric_warehouse_key_coerced():
    assert add_item(item(stock={9: 1}))["stock"] == {"9": 1}


def test_label():
    assert price_label(item(category="toy", price="1.0")) == "toy: 1.0"
