import numpy as np
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class MeterReadingSeries:
    meter_id: str
    reading_type: str
    timestamps_hours: np.ndarray
    values: np.ndarray

    def __post_init__(self):
        self.timestamps_hours = np.asarray(self.timestamps_hours, dtype=np.float_)
        self.values = np.asarray(self.values, dtype=np.float_)

    def is_monotonic_increasing(self) -> bool:
        if len(self.values) <= 1:
            return True
        diffs = np.diff(self.values)
        return bool(np.alltrue(diffs >= 0.0))

    def are_timestamps_ordered(self) -> bool:
        if len(self.timestamps_hours) <= 1:
            return True
        dt = np.diff(self.timestamps_hours)
        return bool(np.alltrue(dt > 0.0))

    def calculate_total_energy(self) -> float:
        if not self.are_timestamps_ordered():
            raise ValueError(f"Timestamps for meter {self.meter_id} are not strictly increasing.")
        if self.reading_type == "cumulative_kwh":
            if not self.is_monotonic_increasing():
                raise ValueError(f"Meter {self.meter_id} has negative consumption increments.")
            return float(self.values[-1] - self.values[0])
        elif self.reading_type == "demand_kw":
            integrated = np.trapz(self.values, self.timestamps_hours)
            return float(integrated)
        else:
            raise ValueError(f"Unsupported reading_type: {self.reading_type}")

    def peak_demand_kw(self) -> float:
        if self.reading_type == "demand_kw":
            return float(np.max(self.values))
        else:
            if len(self.values) <= 1:
                return 0.0
            dt = np.diff(self.timestamps_hours)
            dkwh = np.diff(self.values)
            kw = dkwh / dt
            return float(np.max(kw))

@dataclass
class TariffPlan:
    plan_id: str
    standing_charge_daily: float
    rate_per_kwh: Optional[float] = None
    demand_rate_per_kw: float = 0.0
    loss_factors: Optional[List[float]] = None

    def get_compounded_loss_multipliers(self) -> np.ndarray:
        if not self.loss_factors:
            return np.array([1.0], dtype=np.float_)
        factors = np.asarray(self.loss_factors, dtype=np.float_)
        return np.cumproduct(factors)

    def total_loss_multiplier(self) -> float:
        multipliers = self.get_compounded_loss_multipliers()
        return float(multipliers[-1])
