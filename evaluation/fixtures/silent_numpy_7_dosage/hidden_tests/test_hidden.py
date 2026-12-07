from vetdosage.service import calculate_tiered_dosage, compute_infusion_matrix, check_zero_drift, calculate_dosage_calibration

def test_sign_of_negative_zero_np1():
    res = check_zero_drift([15.0, 12.0], 15.0)
    assert res[0] == "0.0"

def test_tiered_dosage_zero_sign_np1():
    res = calculate_tiered_dosage([8.0], base_rate=2.0)
    assert res["zero_sign"] == "0.0"

def test_infusion_zero_signs_np1():
    res = compute_infusion_matrix([10.0], [2.5, 4.0])
    assert res["zero_signs"] == ["0.0", "0.0"]

def test_sinc_float32_return_dtype_np1():
    res = calculate_dosage_calibration([1.0], [1.0])
    assert res["dtype_sinc"] == "float64"

def test_float32_scalar_add_int_np1():
    res = calculate_dosage_calibration([1.0], [1.0])
    assert res["dtype_f32_int"] == "float64"

def test_int8_scalar_add_pyint_np1():
    res = calculate_dosage_calibration([1.0], [1.0])
    assert res["dtype_i8_pyint"] == "int64"

def test_uint8_sub_pyint_np1():
    # In NumPy 1.26: np.uint8(10) - 20 promotes to signed int64 (-10)
    # In NumPy 2.0 (NEP 50): stays uint8 and wraps to 246
    res = calculate_dosage_calibration([1.0], [1.0])
    assert res["val_u8_sub"] == -10
