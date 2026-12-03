from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field, validator, root_validator


class GeoPoint(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)

    class Config:
        allow_population_by_field_name = True


class TelemetryPing(BaseModel):
    vehicle_id: str = Field(..., regex=r"^VEH-[A-Z0-9]{4,8}$", alias="vehicleId")
    location: GeoPoint
    speed_kmh: float = Field(0.0, ge=0.0, le=200.0, alias="speedKmh")
    fuel_percent: float = Field(..., ge=0.0, le=100.0, alias="fuelPercent")
    engine_temp_c: float = Field(..., alias="engineTempC")
    status: str = Field("idle")
    active_delivery_id: Optional[str] = Field(None, alias="activeDeliveryId")

    class Config:
        allow_population_by_field_name = True
        validate_assignment = True

    @validator("location", pre=True)
    def parse_location_input(cls, v):
        if isinstance(v, (list, tuple)) and len(v) == 2:
            return {"lat": v[0], "lon": v[1]}
        return v

    @validator("status")
    def validate_status(cls, v):
        valid = {"idle", "en_route", "parked", "servicing"}
        v_lower = str(v).lower()
        if v_lower not in valid:
            raise ValueError(f"Status '{v}' is invalid; must be one of {valid}")
        return v_lower

    @root_validator
    def check_status_vs_speed(cls, values):
        status = values.get("status")
        speed = values.get("speed_kmh")
        if status == "parked" and speed is not None and speed > 1.0:
            raise ValueError("Vehicle cannot be parked while speed > 1.0 km/h")
        return values


class DeliveryStop(BaseModel):
    stop_id: str = Field(..., alias="stopId")
    recipient_name: str = Field(..., alias="recipientName")
    address: str
    location: GeoPoint
    status: str = Field("pending")
    notes: Optional[str] = None

    class Config:
        allow_population_by_field_name = True

    @validator("location", pre=True)
    def parse_stop_location(cls, v):
        if isinstance(v, (list, tuple)) and len(v) == 2:
            return {"lat": v[0], "lon": v[1]}
        return v


class RoutePlan(BaseModel):
    route_id: str = Field(..., regex=r"^RT-[0-9]{4,6}$", alias="routeId")
    assigned_vehicle_id: str = Field(..., alias="assignedVehicleId")
    stops: List[DeliveryStop] = []

    class Config:
        allow_population_by_field_name = True


class VehicleState(BaseModel):
    vehicle_id: str = Field(..., alias="vehicleId")
    last_ping: Optional[TelemetryPing] = Field(None, alias="lastPing")
    current_route: Optional[RoutePlan] = Field(None, alias="currentRoute")
    total_pings: int = Field(0, alias="totalPings")
    breadcrumb_trail: List[GeoPoint] = Field(default_factory=list, alias="breadcrumbTrail")

    class Config:
        allow_population_by_field_name = True
