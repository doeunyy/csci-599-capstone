import pytest
from routedispatch.service import (
    compute_route_metrics,
    analyze_delivery_efficiency,
    audit_fleet_compliance,
)


def test_compute_route_metrics_standard():
    route = {
        "route_id": "RT-VISIBLE-1",
        "legs": [
            {"start_node": "Depot", "end_node": "Store_A", "distance_km": 10.0, "load_kg": 2000.0},
            {"start_node": "Store_A", "end_node": "Store_B", "distance_km": 20.0, "load_kg": 1000.0},
        ],
    }
    metrics = compute_route_metrics(route)
    assert metrics["route_id"] == "RT-VISIBLE-1"
    assert metrics["total_distance_km"] == 30.0
    assert metrics["total_ton_km"] == 50.0
    assert metrics["is_valid"] is True


def test_analyze_delivery_efficiency():
    route = {
        "route_id": "RT-VISIBLE-2",
        "legs": [
            {"start_node": "A", "end_node": "B", "distance_km": 15.0, "load_kg": 1000.0},
            {"start_node": "B", "end_node": "C", "distance_km": 25.0, "load_kg": 800.0},
        ],
    }
    factors = [1.05, 1.10]
    result = analyze_delivery_efficiency(route, factors)
    assert result["route_id"] == "RT-VISIBLE-2"
    assert result["cumulative_factors"] == [1.05, 1.155]
    assert result["adjusted_loads_kg"] == [1050.0, 924.0]
    assert result["max_wear_leg_index"] == 0


def test_audit_fleet_compliance_capacity_limit():
    routes = [
        {
            "route_id": "RT-OK",
            "legs": [
                {"start_node": "H1", "end_node": "H2", "distance_km": 30.0, "load_kg": 1200.0},
            ],
        },
        {
            "route_id": "RT-HEAVY",
            "legs": [
                {"start_node": "H1", "end_node": "H3", "distance_km": 20.0, "load_kg": 2600.0},
            ],
        },
    ]
    profile = {"max_capacity_kg": 2000.0, "max_leg_distance_km": 50.0}
    audit = audit_fleet_compliance(routes, profile)
    assert audit["compliant_routes"] == ["RT-OK"]
    assert len(audit["violations"]) == 1
    assert audit["violations"][0]["route_id"] == "RT-HEAVY"
    assert audit["violations"][0]["reasons"] == ["capacity_exceeded"]
