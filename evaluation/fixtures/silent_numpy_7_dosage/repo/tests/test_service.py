from vetdosage.service import calculate_tiered_dosage, compute_infusion_matrix, check_zero_drift

def test_calculate_tiered_dosage_bounds():
    res = calculate_tiered_dosage([5.0, 10.0, 15.0], base_rate=2.0, max_dose=25.0)
    assert len(res["doses"]) == 3
    assert res["doses"] == [10.0, 20.0, 25.0]

def test_compute_infusion_matrix_output():
    res = compute_infusion_matrix([10.0, 20.0, 30.0], [1.0, 2.0])
    assert res["rates"] == [10.0, 20.0, 30.0]
    assert len(res["zero_signs"]) == 2

def test_check_zero_drift_length():
    drift = check_zero_drift([10.0, 8.0], 10.0)
    assert len(drift) == 2
    assert drift[1] == "1.0"
