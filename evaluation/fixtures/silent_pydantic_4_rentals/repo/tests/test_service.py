from bikerent.service import create_contract, export_contract_dict

def test_create_contract_basic():
    data = {
        "contract_id": "C-101",
        "customer_name": "Alice",
        "items": [
            {"item_id": "B-01", "hourly_rate": 15.0}
        ],
        "terms_accepted": True
    }
    res = create_contract(data)
    assert res["contract_id"] == "C-101"
    assert res["total_rate"] == 15.0
    assert len(res["items"]) == 1

def test_export_contract_dict():
    data = {
        "contract_id": "C-102",
        "customer_name": "Bob",
        "items": [
            {"item_id": "B-02", "hourly_rate": 20.0}
        ]
    }
    res = export_contract_dict(data)
    assert res["contract_id"] == "C-102"
    assert res["customer_name"] == "Bob"

def test_create_contract_discount():
    data = {
        "contract_id": "C-103",
        "customer_name": "Charlie",
        "discount_percent": 10,
        "items": [
            {"item_id": "B-03", "hourly_rate": 10.0},
            {"item_id": "B-04", "hourly_rate": 10.0}
        ]
    }
    res = create_contract(data)
    assert res["total_rate"] == 18.0
