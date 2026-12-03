from tracklabel.service import register_manifest, update_event_checkpoint, duplicate_with_override, format_summary

def test_union_order_left_to_right_coercion():
    payload = {
        "tracking_id": "TRK-8801",
        "weight_kg": 1.5,
        "status_code": 200,
        "route_id": "105"
    }
    res = register_manifest(payload)
    assert res["route_id"] == 105
    assert type(res["route_id"]) is int

def test_anystr_strip_whitespace_config():
    payload = {
        "tracking_id": "  TRK-8802  ",
        "weight_kg": 2.0,
        "status_code": 200,
        "route_id": "RT-100",
        "customer_notes": "  Deliver to front desk  ",
        "tags": ["  urgent  "]
    }
    res = register_manifest(payload)
    assert res["tracking_id"] == "TRK-8802"
    assert res["customer_notes"] == "Deliver to front desk"
    assert res["tags"] == ["urgent"]

def test_validator_always_none_handling():
    payload = {
        "tracking_id": "TRK-8803",
        "weight_kg": 3.0,
        "status_code": 200,
        "route_id": 1
    }
    res = register_manifest(payload)
    assert res["customer_notes"] == "N/A"

def test_copy_update_unvalidated_injection():
    payload = {
        "tracking_id": "TRK-8804",
        "weight_kg": 2.5,
        "status_code": 200,
        "route_id": 2
    }
    res = duplicate_with_override(payload, {"status_code": "not_an_int"})
    assert res["status_code"] == "not_an_int"

def test_validate_assignment_float_truncation():
    payload = {
        "tracking_id": "TRK-8805",
        "weight_kg": 1.0,
        "status_code": 200,
        "route_id": 3,
        "events": [{"event_code": "SCAN", "location": "HUB", "checkpoint_index": 0}]
    }
    res = update_event_checkpoint(payload, 0, 7.8)
    assert res["events"][0]["checkpoint_index"] == 7
    assert type(res["events"][0]["checkpoint_index"]) is int

def test_format_summary_dict_output_structure():
    payload = {
        "tracking_id": "TRK-8806",
        "weight_kg": 4.0,
        "status_code": 100,
        "route_id": 9,
        "metadata": {"client": "acme"},
        "events": [{"event_code": "DISPATCH", "location": "DEPOT", "checkpoint_index": 1}]
    }
    res = format_summary(payload)
    assert "events" not in res
    assert res == {
        "tracking_id": "TRK-8806",
        "weight_kg": 4.0,
        "customer_notes": "N/A",
        "tags": [],
        "status_code": 100,
        "metadata": {"client": "acme"},
        "route_id": 9
    }
