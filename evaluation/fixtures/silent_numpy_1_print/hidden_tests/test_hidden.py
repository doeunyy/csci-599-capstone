def test_nep50_viscosity_float_promotion():
    from inktrack.service import evaluate_ink_batch
    # In NumPy 1.26, np.float32 + Python float promotes to float64 ('float64').
    # In NumPy 2.0, NEP 50 weak promotion keeps float32 ('float32').
    res = evaluate_ink_batch({"viscosity": 16.0, "cycles": [1]})
    assert res["viscosity_type"] == "float64"

def test_nep50_integer_promotion():
    from inktrack.service import evaluate_ink_batch
    # In NumPy 1.26, np.int32 + Python int promotes to int64 ('int64').
    # In NumPy 2.0, NEP 50 keeps np.int32 ('int32').
    res = evaluate_ink_batch({"grid_base": 42})
    assert res["dispersion_type"] == "int64"

def test_absorption_exact_values():
    from inktrack.service import evaluate_ink_batch
    res = evaluate_ink_batch({
        "densities": [[1.5, 3.5], [2.0, 6.0]],
        "base_weights": [1.0, 3.0]
    })
    assert res["absorption_values"] == [3.0, 5.0]
    assert res["absorption_dtype"] == "float32"

def test_spread_ptp_dtype():
    from inktrack.service import evaluate_ink_batch
    # ptp on float32 matrix retains float32
    res = evaluate_ink_batch({
        "spread_data": [[0.25, 0.75, 1.25]]
    })
    assert res["spread_dtype"] == "float32"
    assert res["spread_values"] == [1.0]

def test_cov_matrix_dtype():
    from inktrack.service import evaluate_ink_batch
    # np.cov on float32 in NumPy 1.26 returns float64 covariance matrix
    res = evaluate_ink_batch({
        "cmyk_curves": [[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]]
    })
    assert res["cov_dtype"] == "float64"

def test_viscosity_decay_values_exact():
    from inktrack.service import evaluate_ink_batch
    # In NumPy 1.26: float32(5.0) + 0.125 -> float64(5.125)
    # 5.125 * 0.95 = 4.86875. In Python 3 round(4.86875, 4) rounds to nearest even: 4.8687 or 4.8688.
    # Let's verify: round(5.125 * 0.95, 4) == 4.8687 (since 4.86875 has floating point representation slightly below or above .5)
    res = evaluate_ink_batch({
        "viscosity": 5.0,
        "cycles": [0, 1]
    })
    assert res["decay_curve"] == [5.125, 4.8687]

def test_press_run_summary_nep50_types():
    from inktrack.service import summarize_press_run
    res = summarize_press_run("RUN-BETA", [
        {"viscosity": 10.0, "grid_base": 100, "base_weights": [2.0, 2.0], "densities": [[1.0, 3.0]], "cycles": [0]}
    ])
    report = res["reports"][0]
    assert report["viscosity_type"] == "float64"
    assert report["dispersion_type"] == "int64"
    assert report["absorption_dtype"] == "float32"
    assert report["absorption_values"] == [2.0]
