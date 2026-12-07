"""Service functions for route dispatch, telemetry estimation, and compliance."""

from typing import Any, Dict, List
import numpy as np
from routedispatch.models import RouteManifest, VehicleLimits


def compute_route_metrics(route_data: Dict[str, Any]) -> Dict[str, Any]:
    """Calculates route distance, ton-kilometers via trapezoidal work integration, and average load."""
    manifest = RouteManifest.from_dict(route_data)
    if not manifest.legs:
        return {
            "route_id": manifest.route_id,
            "total_distance_km": 0.0,
            "total_ton_km": 0.0,
            "average_load_kg": 0.0,
            "is_valid": True,
        }

    distances = manifest.distances_array()
    loads = manifest.loads_array()
    cum_dist = manifest.cumulative_distances()

    step_loads_tons = np.insert(loads / 1000.0, 0, loads[0] / 1000.0)
    ton_km_raw = np.trapz(step_loads_tons, cum_dist)
    ton_km = float(np.round_(ton_km_raw, decimals=3))

    total_distance = float(np.round_(float(np.sum(distances)), decimals=2))
    avg_load = float(np.round_(float(np.mean(loads)), decimals=2))
    is_valid = manifest.validate_positive_distances()

    return {
        "route_id": manifest.route_id,
        "total_distance_km": total_distance,
        "total_ton_km": ton_km,
        "average_load_kg": avg_load,
        "is_valid": is_valid,
    }


def analyze_delivery_efficiency(
    route_data: Dict[str, Any],
    degradation_factors: List[float],
) -> Dict[str, Any]:
    """Evaluates cumulative degradation across sequential delivery legs."""
    manifest = RouteManifest.from_dict(route_data)
    if not manifest.legs:
        return {
            "route_id": manifest.route_id,
            "cumulative_factors": [],
            "adjusted_loads_kg": [],
            "max_wear_leg_index": None,
        }

    factors_arr = np.array(degradation_factors, dtype=np.float64)
    loads_arr = manifest.loads_array()

    cum_factors = np.cumproduct(factors_arr)
    adjusted_loads = loads_arr * cum_factors

    rounded_factors = np.round_(cum_factors, decimals=4).tolist()
    rounded_adjusted = np.round_(adjusted_loads, decimals=2).tolist()
    max_idx = int(np.argmax(adjusted_loads))

    return {
        "route_id": manifest.route_id,
        "cumulative_factors": rounded_factors,
        "adjusted_loads_kg": rounded_adjusted,
        "max_wear_leg_index": max_idx,
    }


def simulate_telemetry_fuel_cost(
    route_data: Dict[str, Any],
    base_rate_per_km: float,
    compact_telemetry: bool = False,
) -> Dict[str, Any]:
    """Calculates fuel costs, preserving float32 precision under compact telemetry mode."""
    manifest = RouteManifest.from_dict(route_data)
    dtype_target = np.float32 if compact_telemetry else np.float64
    distances = manifest.distances_array(dtype=dtype_target)

    leg_costs = distances * base_rate_per_km
    dtype_name = leg_costs.dtype.name

    rounded_leg_costs = np.round_(leg_costs, decimals=3).tolist()
    total_cost = float(np.round_(float(np.sum(leg_costs)), decimals=2))

    return {
        "route_id": manifest.route_id,
        "leg_fuel_costs": rounded_leg_costs,
        "total_fuel_cost": total_cost,
        "dtype_used": dtype_name,
    }


def audit_fleet_compliance(
    routes: List[Dict[str, Any]],
    vehicle_profile: Dict[str, Any],
) -> Dict[str, Any]:
    """Audits delivery routes against load and distance restrictions."""
    max_cap = vehicle_profile.get("max_capacity_kg", np.Inf)
    max_dist = vehicle_profile.get("max_leg_distance_km", np.Inf)
    limits = VehicleLimits(max_capacity_kg=max_cap, max_leg_distance_km=max_dist)

    compliant = []
    violations = []

    for r_data in routes:
        manifest = RouteManifest.from_dict(r_data)
        has_positive_dist = manifest.validate_positive_distances()
        is_overloaded = False
        leg_distance_exceeded = False

        if not limits.is_unbounded_capacity():
            is_overloaded = manifest.check_overload(limits.max_capacity_kg)

        if not limits.is_unbounded_distance():
            dists = manifest.distances_array()
            leg_distance_exceeded = bool(np.sometrue(dists > limits.max_leg_distance_km))

        if has_positive_dist and not is_overloaded and not leg_distance_exceeded:
            compliant.append(manifest.route_id)
        else:
            reasons = []
            if not has_positive_dist:
                reasons.append("non_positive_distance")
            if is_overloaded:
                reasons.append("capacity_exceeded")
            if leg_distance_exceeded:
                reasons.append("leg_distance_exceeded")
            violations.append({
                "route_id": manifest.route_id,
                "reasons": reasons,
            })

    return {
        "compliant_routes": compliant,
        "violations": violations,
        "capacity_unbounded": limits.is_unbounded_capacity(),
        "distance_unbounded": limits.is_unbounded_distance(),
    }
