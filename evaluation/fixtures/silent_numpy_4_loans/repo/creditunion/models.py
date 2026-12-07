import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class PlanMetrics:
    plan_name: str
    schedule: List[float]
    cumulative_interest: List[float]
    category_code: str
    effective_rate_bps: int
    summary_rating: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_name": self.plan_name,
            "schedule": self.schedule,
            "cumulative_interest": self.cumulative_interest,
            "category_code": self.category_code,
            "effective_rate_bps": self.effective_rate_bps,
            "summary_rating": self.summary_rating,
        }

def compute_monthly_interest_curve(principal: float, annual_rate: float, months: int) -> np.ndarray:
    monthly_rate = annual_rate / 12.0
    if monthly_rate == 0.0:
        return np.zeros(months, dtype=float)
    factor = (1.0 + monthly_rate) ** months
    pmt = principal * (monthly_rate * factor) / (factor - 1.0)
    balance = principal
    interest_portions = []
    for _ in range(months):
        interest = balance * monthly_rate
        interest_portions.append(interest)
        balance -= (pmt - interest)
    return np.array(interest_portions, dtype=float)
