from typing import Dict, Any, List, Optional
from fleettrack.models import VehicleState, TelemetryPing, RoutePlan


def ingest_telemetry(vehicle_state_data: Dict[str, Any], ping_data: Dict[str, Any]) -> Dict[str, Any]:
    state = VehicleState.parse_obj(vehicle_state_data)
    ping = TelemetryPing.parse_obj(ping_data)

    if state.vehicle_id != ping.vehicle_id:
        raise ValueError(
            f"Telemetry vehicle_id {ping.vehicle_id} does not match state vehicle_id {state.vehicle_id}"
        )

    new_trail = (state.breadcrumb_trail + [ping.location])[-5:]
    updated_state = state.copy(
        update={
            "last_ping": ping,
            "total_pings": state.total_pings + 1,
            "breadcrumb_trail": new_trail,
        }
    )
    return updated_state.dict(by_alias=True, exclude_none=True)


def assign_route(vehicle_state_data: Dict[str, Any], route_data: Dict[str, Any]) -> Dict[str, Any]:
    state = VehicleState.parse_obj(vehicle_state_data)
    route = RoutePlan.parse_obj(route_data)

    if state.vehicle_id != route.assigned_vehicle_id:
        raise ValueError(
            f"Route assigned to {route.assigned_vehicle_id}, cannot assign to {state.vehicle_id}"
        )

    updated_state = state.copy(update={"current_route": route})
    return updated_state.dict(by_alias=True, exclude_none=True)


def complete_stop(vehicle_state_data: Dict[str, Any], stop_id: str, completion_notes: Optional[str] = None) -> Dict[str, Any]:
    state = VehicleState.parse_obj(vehicle_state_data)
    if not state.current_route:
        raise ValueError("Vehicle has no active route assigned")

    found = False
    updated_stops = []
    for stop in state.current_route.stops:
        if stop.stop_id == stop_id:
            found = True
            updated_stop = stop.copy(
                update={
                    "status": "completed",
                    "notes": completion_notes if completion_notes is not None else stop.notes,
                }
            )
            updated_stops.append(updated_stop)
        else:
            updated_stops.append(stop)

    if not found:
        raise ValueError(f"Stop ID '{stop_id}' not found in current route")

    updated_route = state.current_route.copy(update={"stops": updated_stops})
    updated_state = state.copy(update={"current_route": updated_route})
    return updated_state.dict(by_alias=True, exclude_none=True)


def check_telemetry_alerts(ping_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    ping = TelemetryPing.parse_obj(ping_data)
    alerts: List[Dict[str, Any]] = []

    if ping.speed_kmh > 105.0:
        alerts.append({
            "code": "SPEED_EXCEEDED",
            "severity": "CRITICAL",
            "message": f"Speed limit exceeded: {ping.speed_kmh} km/h (limit 105.0)",
        })
    if ping.fuel_percent < 15.0:
        alerts.append({
            "code": "FUEL_LOW",
            "severity": "WARNING",
            "message": f"Fuel level low: {ping.fuel_percent}% remaining",
        })
    if ping.engine_temp_c > 105.0:
        alerts.append({
            "code": "ENGINE_OVERHEAT",
            "severity": "CRITICAL",
            "message": f"Engine overheating: {ping.engine_temp_c} C (threshold 105.0 C)",
        })
    return alerts
