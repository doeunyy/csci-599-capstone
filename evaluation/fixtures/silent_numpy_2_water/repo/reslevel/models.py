import numpy as np
from typing import List, Dict, Any


def build_sensor_cube(series: List[Dict[str, Any]]) -> np.ndarray:
    return np.array([s["levels"] for s in series], dtype=np.float64)


def compute_correlations(base_level: np.ndarray, target_level: np.ndarray) -> Dict[str, Any]:
    return {"base_len": len(base_level), "target_len": len(target_level)}
