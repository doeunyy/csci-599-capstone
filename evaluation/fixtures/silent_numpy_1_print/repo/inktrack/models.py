import numpy as np

def estimate_absorption_rates(densities, base_weights):
    d = np.asarray(densities, dtype=np.float32)
    w = np.asarray(base_weights, dtype=np.float32)
    # Silent behavior 1: np.average without explicit returned=True
    # In NumPy 1.26, np.average(float32, weights=float32) returns float32 dtype array
    # But wait, to be robust with dtype promotion: np.mean with float16 or float32
    # Let's compute weighted average manually or use np.average
    avg = np.average(d, weights=w, axis=-1)
    return avg

def analyze_gamut_spread(spread_matrix):
    m = np.asarray(spread_matrix, dtype=np.float32)
    # Silent behavior 2: np.ptp (peak to peak) preserves float32
    spread = np.ptp(m, axis=-1)
    return spread

def compute_ink_correlations(cmyk_curves):
    arr = np.asarray(cmyk_curves, dtype=np.float32)
    # Silent behavior 3: np.cov on float32 array in NumPy 1.x returns float64, in 2.x returns float32 or float64
    # Another silent change: np.array scalar string formatting / repr
    # Or np.signbit / np.sign on NaN, or NEP 50 type promotion
    cov = np.cov(arr, bias=True)
    return cov

def calculate_viscosity_decay(initial_viscosity, cycles):
    # Silent behavior 4: NEP 50 type promotion
    # In NumPy 1.26: np.float32(v) + float(0.125) produces np.float64.
    # In NumPy 2.0: NEP 50 keeps np.float32.
    v = np.float32(initial_viscosity)
    drift = v + 0.125
    rates = [float(drift * (0.95 ** c)) for c in cycles]
    return type(drift).__name__, rates

def assess_pigment_dispersion(dispersion_grid):
    # Silent behavior 5: np.matrix or np.cross or np.sum with keepdims or np.trapz
    # In NumPy 1.x, np.trapz exists; in NumPy 2.x np.trapz was removed or np.trapezoid
    # To ensure it runs silently without errors across 1.x and 2.x:
    # Behavior: np.std with ddof on integers, or type promotion with np.int32 and python int.
    # In NumPy 1.26: np.int32(10) + 1 produces np.int64 on 64-bit systems (or int32 on 2.0 with NEP 50!)
    # Specifically: np.int32(5) + 2 in NumPy 1.26 returns int64; in NumPy 2.0 NEP 50 returns int32.
    val = np.int32(dispersion_grid) + 1
    return type(val).__name__
