from marathonsplits.service import analyze_runner_splits

def test_bonus_dtype_promotion_numpy1():
    # In NumPy 1.26, float32 array + python float remains float32.
    # In NumPy 2.x, it promotes to float64.
    splits = [1000.0, 2050.0, 3120.0, 4200.0]
    res = analyze_runner_splits(splits)
    assert res["bonus_dtype"] == "float32"

def test_bonus_first_split_float32_precision():
    # In NumPy 1.26: 1000.0 (float32) + 0.123456789 produces float32(1000.123474)
    # In NumPy 2.x: promotes to float64: 1000.0 + 0.123456789 = 1000.123457
    splits = [1000.0, 2000.0]
    res = analyze_runner_splits(splits)
    assert res["bonus_first_split"] == 1000.123474

def test_min_diff_scalar_repr():
    # In NumPy 1.26, repr(np.float64(1020.0)) is '1020.0'.
    # In NumPy 2.x, repr(np.float64(1020.0)) is 'np.float64(1020.0)'.
    splits = [1000.0, 2020.0, 3050.0]
    res = analyze_runner_splits(splits)
    assert res["min_diff_repr"] == "1020.0"

def test_is_fast_bool_repr():
    # In NumPy 1.26, repr(np.bool_(True)) is 'True'.
    # In NumPy 2.x, repr(np.bool_(True)) is 'np.True_'.
    splits = [500.0, 1400.0, 2300.0]
    res = analyze_runner_splits(splits)
    assert res["is_fast_repr"] == "True"

def test_split_count_int64_repr():
    # In NumPy 1.26, repr(np.int64(2)) is '2'.
    # In NumPy 2.x, repr(np.int64(2)) is 'np.int64(2)'.
    splits = [1000.0, 2100.0, 3200.0]
    res = analyze_runner_splits(splits)
    assert res["split_count_repr"] == "2"

def test_is_fortran_1d_array():
    # In NumPy 1.26, np.isfortran(1d_array) is False.
    # In NumPy 2.x, 1D arrays are Fortran-contiguous, so np.isfortran returns True.
    splits = [1000.0, 2100.0, 3200.0]
    res = analyze_runner_splits(splits)
    assert res["is_f_order"] is False

def test_split_count_and_first_diff():
    splits = [1100.0, 2250.0, 3420.0]
    res = analyze_runner_splits(splits)
    assert res["split_count"] == 2
    assert res["first_diff"] == 1150.0
