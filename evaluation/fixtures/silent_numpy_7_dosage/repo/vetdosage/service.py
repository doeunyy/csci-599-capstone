import numpy as np
from vetdosage.models import calculate_species_windows, evaluate_matrix_conditioning

def check_zero_drift(values, baseline):
    diffs = -1.0 * (np.array(values, dtype=np.float64) - baseline)
    signs = np.sign(diffs)
    return [str(s) for s in signs]

def compute_infusion_matrix(flow_rates, factors):
    diff = np.array(factors, dtype=np.float64) * -0.0
    sign_strs = [str(x) for x in np.sign(diff)]
    return {
        "rates": [float(round(r, 2)) for r in flow_rates],
        "zero_signs": sign_strs
    }

def calculate_dosage_calibration(values, factors):
    sign_val = str(np.sign(-0.0))
    type_info = evaluate_matrix_conditioning(None)
    return {
        "zero_sign": sign_val,
        "dtype_sinc": type_info["dtype_sinc"],
        "dtype_f32_int": type_info["dtype_f32_int"],
        "dtype_i8_pyint": type_info["dtype_i8_pyint"],
        "val_u8_sub": type_info["val_u8_sub"]
    }

def calculate_tiered_dosage(weights, base_rate, max_dose=200.0):
    capped, signs = calculate_species_windows(weights, base_rate, max_dose=max_dose)
    calib = calculate_dosage_calibration(weights, [base_rate])
    return {
        "doses": [round(float(x), 2) for x in capped],
        "zero_sign": calib["zero_sign"],
        "dtype_sinc": calib["dtype_sinc"],
        "dtype_f32_int": calib["dtype_f32_int"],
        "dtype_i8_pyint": calib["dtype_i8_pyint"],
        "val_u8_sub": calib["val_u8_sub"]
    }
