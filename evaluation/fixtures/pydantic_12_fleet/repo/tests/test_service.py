import pytest
from fleettrack.service import ingest_telemetry, assign_route, complete_stop, check_telemetry_alerts


def test_ingest_telemetry_success():
    state = {"vehicleId": "VEH-1001", "totalPings": 0, "breadcrumbTrail": []}
    ping = {
        "vehicleId": "VEH-1001",
        "location": [37.7749, -122.4194],
        "speedKmh": 42.0,
        "fuelPercent": 80.0,
        "engineTempC": 90.0,
        "status": "en_route",
    }
    updated = ingest_telemetry(state, ping)
    assert updated["totalPings"] == 1
    assert updated["lastPing"]["speedKmh"] == 42.0
    assert updated["breadcrumbTrail"] == [{"lat": 37.7749, "lon": -122.4194}]


def test_assign_and_complete_stop():
    state = {"vehicleId": "VEH-2002", "totalPings": 0, "breadcrumbTrail": []}
    route = {
        "routeId": "RT-1234",
        "assignedVehicleId": "VEH-2002",
        "stops": [
            {
                "stopId": "STP-1",
                "recipientName": "Sam Jones",
                "address": "100 Market St",
                "location": [37.79, -122.40],
            }
        ],
    }
    assigned_state = assign_route(state, route)
    assert assigned_state["currentRoute"]["routeId"] == "RT-1234"

    completed_state = complete_stop(assigned_state, "STP-1", "Left at front door")
    stops = completed_state["currentRoute"]["stops"]
    assert stops[0]["status"] == "completed"
    assert stops[0]["notes"] == "Left at front door"


def test_check_telemetry_alerts():
    ping = {
        "vehicleId": "VEH-3003",
        "location": {"lat": 37.77, "lon": -122.41},
        "speedKmh": 110.5,
        "fuelPercent": 10.0,
        "engineTempC": 108.0,
        "status": "en_route",
    }
    alerts = check_telemetry_alerts(ping)
    codes = [a["code"] for a in alerts]
    assert "SPEED_EXCEEDED" in codes
    assert "FUEL_LOW" in codes
    assert "ENGINE_OVERHEAT" in codes
