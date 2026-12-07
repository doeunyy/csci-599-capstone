import pytest
from phonerepair.service import register_repair_job, add_replacement_parts, summarize_job


def test_register_repair_job():
    data = {
        "id": "JOB-101",
        "customer": {
            "full_name": " alice smith ",
            "contact_number": "555-0199",
            "alternate_emails": ["alice@example.com"],
        },
        "device_model": "iPhone 12",
        "items": [
            {"part_code": "SCR-IP12", "quantity": 1, "unit_cost": 89.99}
        ],
    }
    res = register_repair_job(data)
    assert res["customer"]["full_name"] == "Alice Smith"
    assert res["device_model"] == "iPhone 12"
    assert len(res["items"]) == 1


def test_add_replacement_parts():
    data = {
        "id": "JOB-102",
        "customer": {
            "full_name": "Bob Jones",
            "contact_number": "555-0144",
        },
        "device_model": "Pixel 6",
        "items": [],
    }
    new_parts = [
        {"part_code": "BAT-PX6", "quantity": 1, "unit_cost": 45.0},
        {"part_code": "ADH-PX6", "quantity": 2, "unit_cost": 5.0},
    ]
    res = add_replacement_parts(data, new_parts)
    assert len(res["items"]) == 2
    assert res["metadata"]["total_estimate"] == 55.0


def test_summarize_job():
    data = {
        "id": "JOB-103",
        "customer": {
            "full_name": "charlie brown",
            "contact_number": "555-0188",
        },
        "device_model": "Galaxy S21",
        "items": [
            {"part_code": "CAM-GS21", "quantity": 1, "unit_cost": 120.0}
        ],
    }
    summary = summarize_job(data)
    assert summary["customer_name"] == "Charlie Brown"
    assert summary["total_cost"] == 120.0
    assert summary["status"] == "received"
