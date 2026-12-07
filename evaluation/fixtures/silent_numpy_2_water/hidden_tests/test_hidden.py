from reslevel.service import calibrate_sensor_reading, analyze_reservoir_telemetry


def test_hidden_shifted_dtype_promotes_to_float64():
    # In NumPy 1.26: np.float32 + python float promotes to float64
    res = calibrate_sensor_reading(12.5, 0.1, 1.0)
    assert res["shifted_dtype"] == "float64"


def test_hidden_shifted_exact_value():
    # In NumPy 1.26: np.float32(12.5) is exact 12.5, + 0.1 (float) gives 12.6 in float64
    # In NumPy 2.0: stays float32 where float32(12.5) + float32(0.1) gives 12.600000381469727
    res = calibrate_sensor_reading(12.5, 0.1, 1.0)
    assert res["shifted_value"] == 12.6


def test_hidden_scalar_repr_numpy1():
    # In NumPy 1.26: repr(np.float64(25.0)) is '25.0', not 'np.float64(25.0)'
    res = calibrate_sensor_reading(20.0, 5.0, 1.0)
    assert res["scalar_repr"] == "25.0"


def test_hidden_clamped_dtype_promotes_to_float64():
    # In NumPy 1.26: np.maximum(np.float32, 0.0) promotes to float64
    res = calibrate_sensor_reading(8.0, 0.0, 1.0)
    assert res["clamped_dtype"] == "float64"


def test_hidden_next_id_dtype_promotes_to_int64():
    # In NumPy 1.26: np.int32 + python int promotes to int64
    res = analyze_reservoir_telemetry(200, [1.0], 2)
    assert res["next_id_dtype"] == "int64"


def test_hidden_next_id_repr_numpy1():
    # In NumPy 1.26: repr(np.int64(202)) is '202', not 'np.int64(202)'
    res = analyze_reservoir_telemetry(200, [1.0], 2)
    assert res["next_id_repr"] == "202"


def test_hidden_first_energy_dtype_promotes_to_float64():
    # In NumPy 1.26: np.power(np.float32, 2.0) promotes to float64
    res = analyze_reservoir_telemetry(42, [5.0], 1)
    assert res["first_energy_dtype"] == "float64"
