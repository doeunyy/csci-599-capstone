from ticketsale.service import create_order, summarize_order, batch_format_tickets

def test_validator_always_pre_default_absent():
    order_payload = {
        "order_id": "ORD-H1",
        "customer": {
            "customer_id": "C-H1",
            "full_name": "Helen Troy",
            "email": "helen@example.com"
        },
        "items": [
            {"ticket_code": "TH-1", "base_price": 75.0, "pass_code": 101}
        ]
    }
    res = create_order(order_payload)
    # In v1, @validator(always=True, pre=True) is called with None when key is absent.
    # In v2, @field_validator(mode='before') does not run for missing fields.
    assert res["items"][0]["notes"] == "standard admission"

def test_union_int_coercion_from_string():
    # In v1, Union[int, str] with numeric string '0042' coerces to int 42 because int is tried first and matches
    # In v2, smart union keeps it as str '0042'
    items_payload = [
        {"ticket_code": "TH-U1", "base_price": 50.0, "pass_code": "0042"}
    ]
    res = batch_format_tickets(items_payload)
    assert res[0]["pass_code"] == 42
    assert isinstance(res[0]["pass_code"], int)

def test_union_int_float_string_coercion():
    # In v1, '123' against Union[int, str] becomes int 123
    items_payload = [
        {"ticket_code": "TH-U2", "base_price": 30.0, "pass_code": "123"}
    ]
    res = batch_format_tickets(items_payload)
    assert res[0]["pass_code"] == 123

def test_allow_population_by_field_name_alias_export():
    order_payload = {
        "order_id": "ORD-H3",
        "customer": {
            "customer_id": "C-H3",
            "full_name": "Jack Ryan",
            "email": "jack@example.com"
        },
        "items": [
            {"ticket_code": "TH-3", "base_price": 30.0, "pass_code": 1}
        ],
        "coupon_code": "DISC10"
    }
    # In v1, allow_population_by_field_name allows populating by field name 'coupon_code'.
    # In v2, ConfigDict(populate_by_name=True) is needed, Config.allow_population_by_field_name is deprecated/ignored.
    res = create_order(order_payload)
    assert res["promo"] == "DISC10"

def test_empty_string_none_validator():
    # In v1, validator(always=True) ran on None even if explicit notes is not passed
    order_payload = {
        "order_id": "ORD-H4",
        "customer": {
            "customer_id": "C-H4",
            "full_name": "Karen Page",
            "email": "karen@example.com"
        },
        "items": [
            {"ticket_code": "TH-4", "base_price": 20.0, "pass_code": 2}
        ]
    }
    res = create_order(order_payload)
    assert res["items"][0]["notes"] is not None
    assert res["items"][0]["notes"] == "standard admission"

def test_union_coercion_in_order_items():
    order_payload = {
        "order_id": "ORD-H5",
        "customer": {
            "customer_id": "C-H5",
            "full_name": "Leo Fitz",
            "email": "fitz@example.com"
        },
        "items": [
            {"ticket_code": "TH-5", "base_price": 200.0, "pass_code": "00999"}
        ]
    }
    res = create_order(order_payload)
    assert res["items"][0]["pass_code"] == 999

def test_summarize_nested_exclude():
    order_payload = {
        "order_id": "ORD-H6",
        "customer": {
            "customer_id": "C-H6",
            "full_name": "Mona Lisa",
            "email": "mona@example.com",
            "metadata": {"vip": True}
        },
        "items": [
            {"ticket_code": "TH-6", "base_price": 100.0, "pass_code": 5}
        ],
        "extra_fees": 15.0,
        "metadata": {"channel": "web"}
    }
    res = summarize_order(order_payload)
    assert "metadata" not in res["customer"]
    assert "metadata" not in res
    assert res["total_payable"] == 115.0
