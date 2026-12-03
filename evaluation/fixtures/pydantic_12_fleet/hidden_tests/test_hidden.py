import pytest
from pydantic import ValidationError
from fleettrack.service import ingest_telemetry, assign_route, complete_stop, check_telemetry_alerts
from fleettrack.models import TelemetryPing, RoutePlan


def test_allow_population_by_field_name_and_alias_dump():
    state = {"vehicle_id": "VEH-X900", "total_pings": 0, "breadcrumb_trail": []}
    ping = {
        "vehicle_id": "VEH-X900",
        "location": {"lat": 25.7617, "lon": -80.1918},
        "speed_kmh": 35.0,
        "fuel_percent": 90.0,
        "engine_temp_c": 88.5,
        "status": "idle",
    }
    result = ingest_telemetry(state, ping)
    expected = {
        "vehicleId": "VEH-X900",
        "totalPings": 1,
        "breadcrumbTrail": [{"lat": 25.7617, "lon": -80.1918}],
        "lastPing": {
            "vehicleId": "VEH-X900",
            "location": {"lat": 25.7617, "lon": -80.1918},
            "speedKmh": 35.0,
            "fuelPercent": 90.0,
            "engineTempC": 88.5,
            "status": "idle",
        },
    }
    assert result == expected


def test_location_pre_validator_sequence_coercion():
    raw_ping = {
        "vehicleId": "VEH-Y100",
        "location": [41.8781, -87.6298],
        "speedKmh": 50.0,
        "fuelPercent": 75.0,
        "engineTempC": 90.0,
        "status": "en_route",
    }
    ping_model = TelemetryPing.parse_obj(raw_ping)
    assert ping_model.location.lat == 41.8781
    assert ping_model.location.lon == -87.6298


def test_root_validator_parked_speed_constraint():
    invalid_ping = {
        "vehicleId": "VEH-Y200",
        "location": [32.7767, -96.7970],
        "speedKmh": 15.0,
        "fuelPercent": 50.0,
        "engineTempC": 91.0,
        "status": "parked",
    }
    with pytest.raises(ValidationError) as excinfo:
        TelemetryPing.parse_obj(invalid_ping)
    assert "Vehicle cannot be parked while speed > 1.0 km/h" in str(excinfo.value)


def test_field_regex_validation_vehicle_id():
    invalid_ping = {
        "vehicleId": "VEH-bad_id!",
        "location": [30.2672, -97.7431],
        "speedKmh": 0.0,
        "fuelPercent": 50.0,
        "engineTempC": 80.0,
        "status": "idle",
    }
    with pytest.raises(ValidationError) as excinfo:
        TelemetryPing.parse_obj(invalid_ping)
    errors = excinfo.value.errors()
    assert any(err["loc"] == ("vehicleId",) and err["type"] == "value_error.str.regex" for err in errors)


def test_route_regex_validation():
    invalid_route = {
        "routeId": "INVALID-ROUTE",
        "assignedVehicleId": "VEH-R100",
        "stops": [],
    }
    with pytest.raises(ValidationError) as excinfo:
        RoutePlan.parse_obj(invalid_route)
    errors = excinfo.value.errors()
    assert any(err["loc"] == ("routeId",) and err["type"] == "value_error.str.regex" for err in errors)


def test_breadcrumb_trail_sliding_window_via_copy():
    state = {"vehicleId": "VEH-Z500", "totalPings": 0, "breadcrumbTrail": []}
    coords = [
        [47.6062, -122.3321],
        [47.6070, -122.3330],
        [47.6080, -122.3340],
        [47.6090, -122.3350],
        [47.6100, -122.3360],
        [47.6110, -122.3370],
    ]
    for pt in coords:
        state = ingest_telemetry(
            state,
            {
                "vehicleId": "VEH-Z500",
                "location": pt,
                "speedKmh": 20.0,
                "fuelPercent": 60.0,
                "engineTempC": 89.0,
                "status": "en_route",
            },
        )
    assert state["totalPings"] == 6
    assert len(state["breadcrumbTrail"]) == 5
    assert state["breadcrumbTrail"][0] == {"lat": 47.6070, "lon": -122.3330}
    assert state["breadcrumbTrail"][-1] == {"lat": 47.6110, "lon": -122.3370}


def test_exclude_none_omits_none_fields():
    state = {"vehicleId": "VEH-K700", "totalPings": 0, "breadcrumbTrail": []}
    route = {
        "routeId": "RT-5555",
        "assignedVehicleId": "VEH-K700",
        "stops": [
            {
                "stopId": "STP-X",
                "recipientName": "Taylor",
                "address": "500 Pine St",
                "location": [45.5152, -122.6784],
            }
        ],
    }
    assigned = assign_route(state, route)
    stop_dict = assigned["currentRoute"]["stops"][0]
    assert "notes" not in stop_dict


def test_status_validator_case_normalization():
    raw_ping = {
        "vehicleId": "VEH-W400",
        "location": [39.9526, -75.1652],
        "speedKmh": 0.0,
        "fuelPercent": 99.0,
        "engineTempC": 82.0,
        "status": "SERVICING",
    }
    ping_model = TelemetryPing.parse_obj(raw_ping)
    assert ping_model.status == "servicing"
