import numpy as np
from inktrack.models import (
    estimate_absorption_rates,
    analyze_gamut_spread,
    compute_ink_correlations,
    calculate_viscosity_decay,
    assess_pigment_dispersion,
)

def evaluate_ink_batch(job_specs):
    densities = job_specs.get("densities", [[1.0, 1.2], [0.8, 0.9]])
    weights = job_specs.get("base_weights", [1.0, 2.0])
    
    avg_arr = estimate_absorption_rates(densities, weights)
    absorption_dtype = str(avg_arr.dtype)
    absorption_vals = [round(float(x), 5) for x in avg_arr.tolist()]
    
    spread_data = job_specs.get("spread_data", [[0.2, 0.8, 0.5], [0.1, 0.7, 0.4]])
    spread_res = analyze_gamut_spread(spread_data)
    spread_dtype = str(spread_res.dtype)
    spread_vals = [round(float(x), 5) for x in spread_res.tolist()]
    
    curves = job_specs.get("cmyk_curves", [[0.1, 0.2, 0.3], [0.3, 0.2, 0.1]])
    cov_matrix = compute_ink_correlations(curves)
    cov_dtype = str(cov_matrix.dtype)
    cov_flat = [round(float(x), 6) for x in cov_matrix.flatten().tolist()]
    
    base_visc = job_specs.get("viscosity", 12.5)
    cycles = job_specs.get("cycles", [1, 2, 3])
    drift_typename, decay_curve = calculate_viscosity_decay(base_visc, cycles)
    
    grid_val = job_specs.get("grid_base", 10)
    disp_type = assess_pigment_dispersion(grid_val)
    
    return {
        "status": "success",
        "absorption_dtype": absorption_dtype,
        "absorption_values": absorption_vals,
        "spread_dtype": spread_dtype,
        "spread_values": spread_vals,
        "cov_dtype": cov_dtype,
        "cov_matrix": cov_flat,
        "viscosity_type": drift_typename,
        "dispersion_type": disp_type,
        "decay_curve": [round(x, 4) for x in decay_curve],
    }

def summarize_press_run(run_id, batch_list):
    total_jobs = len(batch_list)
    results = []
    for batch in batch_list:
        res = evaluate_ink_batch(batch)
        results.append(res)
    return {
        "run_id": run_id,
        "total_jobs": total_jobs,
        "reports": results
    }
