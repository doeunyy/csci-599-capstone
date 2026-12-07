import numpy as np
from typing import List, Dict, Any
from reslevel.models import build_sensor_cube


def calibrate_sensor_reading(raw_reading: float, offset: float, gain: float) -> Dict[str, Any]:
    # Raw sensor data stored as float32
    s_val = np.float32(raw_reading)
    
    # Feature 1 (NEP 50 promotion): in NumPy 1.26, float32 scalar + python float promotes to float64.
    # In NumPy 2.0, python float is weakly typed, so it stays float32.
    shifted = s_val + offset
    
    # Feature 2 (repr of scalar): in NumPy 1.26, repr(np.float64(x)) is str(x) (e.g. '25.0').
    # In NumPy 2.0, repr(np.float64(x)) is 'np.float64(...)'.
    scaled_scalar = np.float64(shifted) * gain
    scalar_repr = repr(scaled_scalar)
    
    # Feature 3 (ufunc promotion): in NumPy 1.26, np.maximum(float32, python float) promotes to float64.
    # In NumPy 2.0, it stays float32.
    clamped = np.maximum(s_val, 0.0)
    
    return {
        "shifted_dtype": type(shifted).__name__,
        "shifted_value": float(shifted),
        "scalar_repr": scalar_repr,
        "scaled_value": float(scaled_scalar),
        "clamped_dtype": type(clamped).__name__,
        "clamped_value": float(clamped)
    }


def analyze_reservoir_telemetry(gauge_id: int, readings: List[float], baseline_step: int) -> Dict[str, Any]:
    # Feature 4 (integer promotion): in NumPy 1.26, int32 scalar + python int promotes to int64.
    # In NumPy 2.0, it stays int32.
    gid = np.int32(gauge_id)
    next_id = gid + baseline_step
    id_repr = repr(next_id)
    
    # Feature 5 (power promotion): in NumPy 1.26, np.power(float32, 2.0) -> float64.
    # In NumPy 2.0, it stays float32.
    first_energy = np.power(np.float32(readings[0]), 2.0) if readings else np.float64(0.0)
    
    return {
        "next_id_dtype": type(next_id).__name__,
        "next_id_repr": id_repr,
        "next_id_val": int(next_id),
        "first_energy_dtype": type(first_energy).__name__,
        "first_energy_val": float(first_energy)
    }
