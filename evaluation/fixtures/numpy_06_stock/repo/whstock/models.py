import numpy as np
from typing import List, Tuple

def compute_daily_demand_stats(demands: List[float]) -> Tuple[float, float, str]:
    demand_arr = np.array(demands, dtype=np.float32)
    scaled = demand_arr * 1.0
    dtype_name = str(scaled.dtype.name)
    mean_val = float(np.mean(demand_arr))
    std_val = float(np.std(demand_arr, ddof=1)) if len(demands) > 1 else 0.0
    return mean_val, std_val, dtype_name

def calculate_safety_stock(std_demand: float, lead_time_days: float, service_factor: float = 1.65) -> float:
    sigma_l = std_demand * np.sqrt(lead_time_days)
    raw_ss = service_factor * sigma_l
    return float(np.round_(raw_ss, decimals=2))

def calculate_reorder_point(mean_demand: float, lead_time_days: float, safety_stock: float) -> float:
    lead_time_demand = mean_demand * lead_time_days
    raw_rop = lead_time_demand + safety_stock
    return float(np.round_(raw_rop, decimals=2))

def evaluate_bin_spread(bin_counts: List[int]) -> Tuple[int, int, int]:
    counts = np.array(bin_counts, dtype=int)
    if counts.size == 0:
        return 0, 0, 0
    spread = int(counts.ptp())
    min_val = int(np.min(counts))
    max_val = int(np.max(counts))
    return min_val, max_val, spread

def verify_thresholds(bin_counts: List[int], min_threshold: int) -> bool:
    counts = np.array(bin_counts, dtype=int)
    return bool(np.alltrue(counts >= min_threshold))

def load_matrix_snapshot(grid: List[List[float]]) -> np.ndarray:
    return np.array(grid, dtype=np.float64, copy=False)

def forecast_lead_times(base_lead_times: List[float], adjustment_factor: float) -> List[float]:
    lt_arr = np.array(base_lead_times, dtype=np.float_)
    adjusted = lt_arr * adjustment_factor
    rounded = np.round_(adjusted, decimals=2)
    return [float(x) for x in rounded]
