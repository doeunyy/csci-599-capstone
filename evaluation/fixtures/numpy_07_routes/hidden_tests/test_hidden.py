import pytest
import numpy as np
from routedispatch.models import RouteManifest, VehicleLimits
from routedispatch.service import (
    compute_route_metrics,
    analyze_delivery_efficiency,
    simulate_telemetry_fuel_cost,
    audit_fleet_compliance,
)


def test_np_trapz_work_integration_uneven_legs():
    route = {
        "route_id": "HIDDEN-TRAPZ",
        "legs": [
            {"start_node": "Depot", "end_node": "Stop1", "distance_km": 5.0, "load_kg": 1000.0},
            {"start_node": "Stop1", "end_node": "Stop2", "distance_km": 15.0, "load_kg": 3000.0},
            {"start_node": "Stop2", "end_node": "Stop3", "distance_km": 20.0, "load_kg": 2000.0},
        ],
    }
    metrics = compute_route_metrics(route)
    assert metrics["total_ton_km"] == 85.0
    assert metrics["total_distance_km"] == 40.0
    assert metrics["average_load_kg"] == 2000.0


def test_np_cumproduct_and_round_factors():
    route = {
        "route_id": "HIDDEN-CUMPROD",
        "legs": [
            {"start_node": "P0", "end_node": "P1", "distance_km": 10.0, "load_kg": 1000.0},
            {"start_node": "P1", "end_node": "P2", "distance_km": 10.0, "load_kg": 1000.0},
            {"start_node": "P2", "end_node": "P3", "distance_km": 10.0, "load_kg": 1000.0},
            {"start_node": "P3", "end_node": "P4", "distance_km": 10.0, "load_kg": 1000.0},
        ],
    }
    factors = [1.1, 1.2, 0.9, 1.05]
    res = analyze_delivery_efficiency(route, factors)
    assert res["cumulative_factors"] == [1.1, 1.32, 1.188, 1.2474]
    assert res["adjusted_loads_kg"] == [1100.0, 1320.0, 1188.0, 1247.4]
    assert res["max_wear_leg_index"] == 1


def test_np_alltrue_validation_distance_checks():
    manifest_valid = RouteManifest.from_dict({
        "route_id": "R-VAL",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 12.4, "load_kg": 500.0},
            {"start_node": "B", "end_node": "C", "distance_km": 0.1, "load_kg": 400.0},
            {"start_node": "C", "end_node": "D", "distance_km": 5.0, "load_kg": 200.0},
        ],
    })
    assert manifest_valid.validate_positive_distances() is True

    manifest_zero = RouteManifest.from_dict({
        "route_id": "R-ZERO",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 12.4, "load_kg": 500.0},
            {"start_node": "B", "end_node": "C", "distance_km": 0.0, "load_kg": 400.0},
        ],
    })
    assert manifest_zero.validate_positive_distances() is False

    manifest_neg = RouteManifest.from_dict({
        "route_id": "R-NEG",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 10.0, "load_kg": 500.0},
            {"start_node": "B", "end_node": "C", "distance_km": -2.5, "load_kg": 400.0},
        ],
    })
    assert manifest_neg.validate_positive_distances() is False


def test_np_sometrue_overload_detection():
    manifest = RouteManifest.from_dict({
        "route_id": "R-OVERLOAD",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 10.0, "load_kg": 800.0},
            {"start_node": "B", "end_node": "C", "distance_km": 15.0, "load_kg": 1200.0},
            {"start_node": "C", "end_node": "D", "distance_km": 20.0, "load_kg": 950.0},
        ],
    })
    assert manifest.check_overload(1500.0) is False
    assert manifest.check_overload(1200.0) is False
    assert manifest.check_overload(1199.9) is True
    assert manifest.check_overload(1100.0) is True


def test_telemetry_float32_dtype_preservation():
    route = {
        "route_id": "R-TELEMETRY",
        "legs": [
            {"start_node": "Node1", "end_node": "Node2", "distance_km": 10.0, "load_kg": 500.0},
            {"start_node": "Node2", "end_node": "Node3", "distance_km": 25.0, "load_kg": 500.0},
            {"start_node": "Node3", "end_node": "Node4", "distance_km": 15.0, "load_kg": 500.0},
        ],
    }
    res_compact = simulate_telemetry_fuel_cost(route, base_rate_per_km=0.25, compact_telemetry=True)
    assert res_compact["dtype_used"] == "float32"
    assert res_compact["leg_fuel_costs"] == [2.5, 6.25, 3.75]
    assert res_compact["total_fuel_cost"] == 12.5

    res_standard = simulate_telemetry_fuel_cost(route, base_rate_per_km=0.25, compact_telemetry=False)
    assert res_standard["dtype_used"] == "float64"


def test_np_inf_vehicle_limits_unbounded():
    limits = VehicleLimits()
    assert limits.max_capacity_kg == np.Inf
    assert limits.is_unbounded_capacity() is True
    assert limits.is_unbounded_distance() is True

    routes = [{
        "route_id": "RT-UNBOUNDED-1",
        "legs": [
            {"start_node": "L1", "end_node": "L2", "distance_km": 500.0, "load_kg": 99999.0},
        ],
    }]
    audit = audit_fleet_compliance(routes, {})
    assert audit["capacity_unbounded"] is True
    assert audit["distance_unbounded"] is True
    assert audit["compliant_routes"] == ["RT-UNBOUNDED-1"]
    assert audit["violations"] == []


def test_compliance_multiple_violations_with_sometrue():
    routes = [
        {
            "route_id": "R1",
            "legs": [{"start_node": "S", "end_node": "E", "distance_km": 10.0, "load_kg": 500.0}],
        },
        {
            "route_id": "R2",
            "legs": [{"start_node": "S", "end_node": "E", "distance_km": 120.0, "load_kg": 1800.0}],
        },
        {
            "route_id": "R3",
            "legs": [{"start_node": "S", "end_node": "E", "distance_km": -5.0, "load_kg": 2500.0}],
        },
    ]
    profile = {"max_capacity_kg": 2000.0, "max_leg_distance_km": 100.0}
    audit = audit_fleet_compliance(routes, profile)
    assert audit["compliant_routes"] == ["R1"]
    assert audit["violations"] == [
        {"route_id": "R2", "reasons": ["leg_distance_exceeded"]},
        {"route_id": "R3", "reasons": ["non_positive_distance", "capacity_exceeded"]},
    ]


def test_exact_rounding_decimals_under_np_round_():
    route = {
        "route_id": "R-ROUND-EXACT",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 3.3333333, "load_kg": 1000.0},
            {"start_node": "B", "end_node": "C", "distance_km": 6.6666667, "load_kg": 1000.0},
        ],
    }
    res = compute_route_metrics(route)
    assert res["total_distance_km"] == 10.0
    assert res["total_ton_km"] == 10.0
    assert res["average_load_kg"] == 1000.0
