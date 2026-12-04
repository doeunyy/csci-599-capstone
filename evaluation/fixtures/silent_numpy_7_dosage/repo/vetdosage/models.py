import numpy as np

def calculate_species_windows(weights, base_dose, max_dose=250.0):
    w = np.array(weights, dtype=np.float32)
    scaled = w * float(base_dose)
    zeros = -0.0 * scaled
    signs = np.sign(zeros)
    capped = np.clip(scaled, 0.0, max_dose)
    return capped, signs

def evaluate_matrix_conditioning(matrix_rows):
    # 1. np.sinc(0.0) return dtype:
    # In NumPy 1.26, np.sinc(np.float32(0.0)) returns float64 scalar
    # In NumPy 2.0, np.sinc preserves float32 input precision
    s_val = np.sinc(np.float32(0.0))
    dtype_sinc = type(s_val).__name__
    
    # 2. int scalar and float32 promotion (NEP 50 scalar vs scalar):
    # In NumPy 1.26, np.float32(1.0) + 1 yields np.float64
    # In NumPy 2.0, np.float32(1.0) + 1 yields np.float32
    f32_add_int = np.float32(1.0) + 1
    dtype_f32_int = type(f32_add_int).__name__
    
    # 3. int8 scalar + python int:
    # In NumPy 1.26: np.int8(5) + 1 yields int64 (default platform integer)
    # In NumPy 2.0: np.int8(5) + 1 yields int8 (NEP 50 weak promotion)
    i8_add_pyint = np.int8(5) + 1
    dtype_i8_pyint = type(i8_add_pyint).__name__
    
    # 4. In NumPy 1.26, np.array([True]) + np.array([True]) yields int8
    # In NumPy 2.0, bool + bool yields bool_ (or boolean addition rule changed to int64 / warning, or NEP 50)
    # Let's use np.mean on float16 array accumulator:
    # In NumPy 1.26: np.mean(np.array([1.0], dtype=np.float16)).dtype is float16
    # In NumPy 2.0: np.mean on float16 computes in float32 / returns float16? Or np.ptp?
    # Another well-documented silent change in NumPy 2.0: np.can_cast(np.float32, np.float64) or
    # NEP 50: (np.float32(2.0) ** 2) -> in NumPy 1.26 it promoted to float64, in 2.0 float32.
    # Or array 0-d representation: repr(np.float64(1.5))
    # What about np.cross on 2D vectors?
    # In NumPy 1.26, np.cross([1, 2], [3, 4]) is a 0-d array (scalar int64: -2)
    # In NumPy 2.0, np.cross requires 3-element vectors (raises ValueError) - not silent!
    # What about np.min_scalar_type / find_common_type:
    # What about np.signbit(-0.0):
    # What about np.correlate([1, 2], [3]) -> dtype?
    # What about np.average dtype:
    # np.average(np.array([10, 20], dtype=np.int32)) in NumPy 1.26 returns float64, in 2.0 float64.
    # What about np.sum on bool array:
    # np.sum(np.array([True, False])) in NumPy 1.26 returns int64 on 64-bit systems.
    # What about NEP 50: np.uint8(10) - 20:
    # In NumPy 1.26: np.uint8(10) - 20 -> int64 (promotes with python int to signed int64)
    # In NumPy 2.0: np.uint8(10) - 20 -> uint8(246) (preserves uint8 under weak promotion)
    u8_sub_pyint = np.uint8(10) - 20
    dtype_u8_sub = type(u8_sub_pyint).__name__

    return {
        "dtype_sinc": dtype_sinc,
        "dtype_f32_int": dtype_f32_int,
        "dtype_i8_pyint": dtype_i8_pyint,
        "val_u8_sub": int(u8_sub_pyint)
    }
