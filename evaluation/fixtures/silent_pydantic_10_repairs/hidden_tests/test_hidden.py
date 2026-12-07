import pytest
from phonerepair.service import register_repair_job, summarize_job


def test_union_str_coercion_to_int():
    # In Pydantic v1, Union[int, str] coerced digit string '200' to int 200.
    # In Pydantic v2 smart union mode, '200' matches str directly without coercion.
    data = {
        "id": "JOB-900",
        "customer": {
            "full_name": "alice cooper",
            "contact_number": "111-0000",
        },
        "device_model": "Pixel 4",
        "diagnostic_code": "200",
    }
    summary = summarize_job(data)
    assert summary["diag_code"] == 200
    assert summary["diag_type"] == "int"


def test_union_str_coercion_another():
    # In Pydantic v1, Union[int, str] coerced '404' to int 404.
    # In Pydantic v2, '404' stays str.
    data = {
        "id": "JOB-901",
        "customer": {
            "full_name": "dave bowman",
            "contact_number": "222-0000",
        },
        "device_model": "HAL Phone",
        "diagnostic_code": "404",
    }
    summary = summarize_job(data)
    assert summary["diag_code"] == 404
    assert summary["diag_type"] == "int"


def test_union_float_int_coercion():
    # In Pydantic v1, Union[float, int] coerced int 5 to float 5.0 because float was first.
    # In Pydantic v2 smart union, int 5 preserves exact int type and value.
    data = {
        "id": "JOB-902",
        "customer": {
            "full_name": "alan bradley",
            "contact_number": "000-2222",
        },
        "device_model": "Grid Terminal",
        "priority_level": 5,
    }
    summary = summarize_job(data)
    assert summary["priority_level"] == 5.0
    assert summary["priority_type"] == "float"


def test_union_float_int_coercion_zero():
    # In Pydantic v1, Union[float, int] with 0 becomes float 0.0.
    # In Pydantic v2, 0 stays int.
    data = {
        "id": "JOB-903",
        "customer": {
            "full_name": "clara oswald",
            "contact_number": "777-3333",
        },
        "device_model": "Tardis Comm",
        "priority_level": 0,
    }
    summary = summarize_job(data)
    assert summary["priority_level"] == 0.0
    assert summary["priority_type"] == "float"


def test_set_field_in_dict_is_set_in_v1():
    # In Pydantic v1, .dict() preserves sets (Set[str] remains set).
    data = {
        "id": "JOB-904",
        "customer": {
            "full_name": "rory williams",
            "contact_number": "777-8888",
            "alternate_emails": ["rory@leadworth.uk"],
        },
        "device_model": "Centurion 5",
    }
    summary = summarize_job(data)
    assert summary["dict_emails_type"] == "set"
    assert summary["emails"] == {"rory@leadworth.uk"}


def test_register_repair_job_extra_fields():
    # Extra fields ignored in Config.extra = 'ignore'
    data = {
        "id": "JOB-905",
        "customer": {
            "full_name": "martha jones",
            "contact_number": "555-6666",
        },
        "device_model": "Stethoscope X",
        "items": [
            {"part_code": "SENSOR-1", "quantity": 1, "unit_cost": 75.0, "supplier_meta": "ABC"}
        ],
    }
    res = register_repair_job(data)
    assert "supplier_meta" not in res["items"][0]
    assert res["items"][0]["part_code"] == "SENSOR-1"
