import numpy as np


def calibrate_sensor_readings(readings, calibration_offset):
    """Calibrate telemetry readings with an offset using np.float_."""
    if not readings:
        return {
            "calibrated": [],
            "dtype": np.dtype(np.float_).name,
            "sample_count": 0,
        }
    raw_arr = np.array(readings, dtype=np.float_)
    calibrated = raw_arr + float(calibration_offset)
    sample_count = int(calibrated.size)
    return {
        "calibrated": calibrated.tolist(),
        "dtype": calibrated.dtype.name,
        "sample_count": sample_count,
    }


def compute_diurnal_variation(readings):
    """Compute peak-to-trough diurnal temperature variation."""
    if not readings:
        return 0.0
    arr = np.array(readings, dtype=np.float_)
    return float(arr.ptp())


def compute_growing_degree_hours(readings, base_temp=10.0, time_step_hours=1.0):
    """Compute thermal time integration using trapezoidal rule via np.trapz."""
    if not readings:
        return 0.0
    arr = np.array(readings, dtype=np.float_)
    if arr.size <= 1:
        return 0.0
    excess = np.maximum(arr - float(base_temp), 0.0)
    integrated = np.trapz(excess, dx=float(time_step_hours))
    return float(integrated)


def evaluate_safety_bounds(readings, min_threshold, max_threshold):
    """Check if all readings fall strictly within safe thresholds using np.alltrue."""
    if not readings:
        return True
    arr = np.array(readings, dtype=np.float_)
    within_bounds = (arr >= float(min_threshold)) & (arr <= float(max_threshold))
    return bool(np.alltrue(within_bounds))


def detect_frost_risk(readings, frost_threshold=2.0):
    """Check if any reading drops below frost threshold using np.sometrue."""
    if not readings:
        return False
    arr = np.array(readings, dtype=np.float_)
    below_freezing = arr <= float(frost_threshold)
    return bool(np.sometrue(below_freezing))


def compute_viability_score(factors):
    """Compute cumulative environmental viability factor product using np.product."""
    if not factors:
        return 1.0
    arr = np.array(factors, dtype=np.float_)
    return float(np.product(arr))


def round_sensor_summary(values_dict, decimals=2):
    """Round summary dictionary metrics using np.round_."""
    if not values_dict:
        return {}
    keys = list(values_dict.keys())
    raw_vals = [values_dict[k] for k in keys]
    rounded_arr = np.round_(raw_vals, decimals=decimals)
    return {k: float(v) for k, v in zip(keys, rounded_arr)}
