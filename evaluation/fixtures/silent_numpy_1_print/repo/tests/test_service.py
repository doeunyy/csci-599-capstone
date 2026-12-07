def test_evaluate_ink_batch_structure():
    from inktrack.service import evaluate_ink_batch
    job = {
        "densities": [[1.1, 1.4], [0.9, 1.2]],
        "base_weights": [1.0, 3.0],
        "spread_data": [[0.1, 0.5], [0.2, 0.8]],
        "cmyk_curves": [[0.2, 0.5], [0.4, 0.1]],
        "viscosity": 10.0,
        "cycles": [1, 2],
        "grid_base": 5,
    }
    res = evaluate_ink_batch(job)
    assert res["status"] == "success"
    assert len(res["absorption_values"]) == 2
    assert len(res["spread_values"]) == 2
    assert len(res["decay_curve"]) == 2
    assert isinstance(res["cov_matrix"], list)

def test_evaluate_ink_batch_defaults():
    from inktrack.service import evaluate_ink_batch
    res = evaluate_ink_batch({})
    assert res["status"] == "success"
    assert len(res["cov_matrix"]) == 4
    assert res["absorption_values"] == [1.13333, 0.86667]

def test_summarize_press_run():
    from inktrack.service import summarize_press_run
    batches = [
        {"viscosity": 14.0, "cycles": [1]},
        {"viscosity": 11.0, "cycles": [2]},
    ]
    summary = summarize_press_run("RUN-2021-001", batches)
    assert summary["run_id"] == "RUN-2021-001"
    assert summary["total_jobs"] == 2
    assert len(summary["reports"]) == 2
