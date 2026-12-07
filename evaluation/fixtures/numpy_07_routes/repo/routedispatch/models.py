"""Data models and validation helpers for delivery routes and vehicle limits."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import numpy as np


@dataclass
class RouteLeg:
    start_node: str
    end_node: str
    distance_km: float
    load_kg: float

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RouteLeg":
        return cls(
            start_node=str(data["start_node"]),
            end_node=str(data["end_node"]),
            distance_km=float(data["distance_km"]),
            load_kg=float(data["load_kg"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "start_node": self.start_node,
            "end_node": self.end_node,
            "distance_km": self.distance_km,
            "load_kg": self.load_kg,
        }


@dataclass
class VehicleLimits:
    max_capacity_kg: float = float(np.Inf)
    max_leg_distance_km: float = float(np.Inf)

    def is_unbounded_capacity(self) -> bool:
        return bool(self.max_capacity_kg == np.Inf)

    def is_unbounded_distance(self) -> bool:
        return bool(self.max_leg_distance_km == np.Inf)


@dataclass
class RouteManifest:
    route_id: str
    legs: List[RouteLeg] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RouteManifest":
        raw_legs = data.get("legs", [])
        legs = [RouteLeg.from_dict(leg) for leg in raw_legs]
        return cls(route_id=str(data.get("route_id", "")), legs=legs)

    def distances_array(self, dtype: Optional[Any] = None) -> np.ndarray:
        vals = [leg.distance_km for leg in self.legs]
        return np.array(vals, dtype=dtype if dtype is not None else np.float64)

    def loads_array(self, dtype: Optional[Any] = None) -> np.ndarray:
        vals = [leg.load_kg for leg in self.legs]
        return np.array(vals, dtype=dtype if dtype is not None else np.float64)

    def cumulative_distances(self) -> np.ndarray:
        dists = self.distances_array()
        if len(dists) == 0:
            return np.array([0.0], dtype=np.float64)
        return np.insert(np.cumsum(dists), 0, 0.0)

    def validate_positive_distances(self) -> bool:
        if not self.legs:
            return True
        dists = self.distances_array()
        return bool(np.alltrue(dists > 0.0))

    def check_overload(self, capacity_limit: float) -> bool:
        if not self.legs:
            return False
        loads = self.loads_array()
        return bool(np.sometrue(loads > capacity_limit))
