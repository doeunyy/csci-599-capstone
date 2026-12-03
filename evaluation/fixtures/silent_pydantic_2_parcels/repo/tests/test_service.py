from tracklabel.service import register_manifest, update_event_checkpoint, duplicate_with_override

def test_register_manifest():
    payload = {
        "tracking_id": "TRK-1001",
        "weight_kg": 2.5,
        "customer_notes": "Handle with care",
        "tags": ["fragile", "express"],
        "status_code": "200",
        "route_id": 42,
        "events": [{"event_code": "DEP", "location": "HUB_A", "checkpoint_index": 1}]
    }
    result = register_manifest(payload)
    assert result["tracking_id"] == "TRK-1001"
    assert result["status_code"] == 200
    assert result["route_id"] == 42
    assert len(result["events"]) == 1

def test_update_event_checkpoint():
    payload = {
        "tracking_id": "TRK-1002",
        "weight_kg": 1.0,
        "status_code": 100,
        "route_id": "RT-99",
        "events": [{"event_code": "ARR", "location": "HUB_B", "checkpoint_index": 1}]
    }
    updated = update_event_checkpoint(payload, 0, 5)
    assert updated["events"][0]["checkpoint_index"] == 5

def test_duplicate_manifest():
    payload = {
        "tracking_id": "TRK-1003",
        "weight_kg": 3.0,
        "status_code": 100,
        "route_id": 10,
        "events": []
    }
    duplicated = duplicate_with_override(payload, {"tracking_id": "TRK-1004"})
    assert duplicated["tracking_id"] == "TRK-1004"
    assert duplicated["weight_kg"] == 3.0
