from bikerent.service import create_contract, export_contract_dict, summarize_inventory

def test_validator_always_pre_default_coercion():
    res = summarize_inventory([{"item_id": "B-501", "hourly_rate": 15.0}])
    assert res["inventory"][0]["notes"] == "standard bike"

def test_validator_always_pre_none_override():
    res = summarize_inventory([{"item_id": "B-502", "hourly_rate": 18.0, "notes": None}])
    assert res["inventory"][0]["notes"] == "standard bike"

def test_union_int_str_coercion_priority():
    data = {
        "contract_id": "C-503",
        "customer_name": "Kevin",
        "items": [{"item_id": "B-503", "hourly_rate": 10.0}],
        "metadata": "42"
    }
    res = create_contract(data)
    assert type(res["metadata"]) is int
    assert res["metadata"] == 42

def test_union_int_str_coercion_priority_second():
    data = {
        "contract_id": "C-504",
        "customer_name": "Laura",
        "items": [{"item_id": "B-504", "hourly_rate": 11.0}],
        "metadata": "0"
    }
    res = export_contract_dict(data)
    assert type(res["metadata"]) is int
    assert res["metadata"] == 0

def test_set_collection_preserved_in_dict():
    items = [{"item_id": "B-505", "hourly_rate": 12.0, "tags": ["mountain", "disc-brakes"]}]
    res = summarize_inventory(items)
    tags = res["inventory"][0]["tags"]
    assert type(tags) is set
    assert tags == {"mountain", "disc-brakes"}

def test_contract_combined_defaults_and_types():
    data = {
        "contract_id": "C-506",
        "customer_name": "Nora",
        "items": [{"item_id": "B-506", "hourly_rate": 25.0, "tags": ["tandem"]}],
        "metadata": "999"
    }
    res = create_contract(data)
    assert type(res["items"][0]["tags"]) is set
    assert type(res["metadata"]) is int
    assert res["items"][0]["notes"] == "standard bike"
