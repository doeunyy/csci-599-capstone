import math
from typing import Dict, Any, List
import numpy as np
from creditunion.models import compute_monthly_interest_curve, PlanMetrics

def evaluate_tier_delta(base: int, step: float) -> str:
    # NEP 50 type promotion between 0-d array (or Python int / int32 array) and float32:
    # In NumPy 1.26: np.array([base], dtype=np.int32) + np.float32(step)
    #   array(1D, int32) + np.float32 scalar promotes to float64!
    # In NumPy 2.0 (NEP 50): int32 + float32 -> float32 (does not promote to float64)
    arr = np.array([base], dtype=np.int32)
    res = arr + np.float32(step)
    return str(res.dtype.name)

def format_rate_boundary(rate: float) -> str:
    # String representation of float32 array element
    # In NumPy 1.26: str(np.float32(1.2)) -> '1.2'
    # In NumPy 2.0: str(np.float32(1.2)) gives Dragon4 short representation '1.2'
    # But np.array([1.2], dtype=np.float32).astype(str)[0]:
    # In NumPy 1.26: '1.2'
    # In NumPy 2.0: '1.2'
    # For repr/str difference on array or scalar:
    # In NumPy 1.26: repr(np.float32(rate)) -> '1.2'
    # In NumPy 2.0: repr(np.float32(rate)) -> 'np.float32(1.2)'
    return repr(np.float32(rate))

def format_matrix_tag(matrix: List[List[float]]) -> str:
    # np.average return dtype on float32 array with integer weights
    # In NumPy 1.26: np.average(np.array([1.0, 2.0], dtype=np.float32), weights=[1, 2]) returns float64
    # In NumPy 2.0: np.average preserves floating point precision and returns float32
    res = np.average(np.array(matrix[0], dtype=np.float32), weights=[1, 2])
    return str(res.dtype.name)

def calculate_polarity_flag(val: float) -> str:
    # Sign of negative zero:
    # In NumPy 1.26: np.sign(np.array([-0.0]))[0] -> 0.0 with positive sign (copysign(1.0, 0.0) == 1.0)
    # In NumPy 2.0: np.sign preserves negative zero: copysign(1.0, -0.0) == -1.0
    res = np.sign(np.array([val], dtype=np.float64))[0]
    if res == 0.0:
        return "NEG_ZERO" if math.copysign(1.0, float(res)) < 0.0 else "POS_ZERO"
    return "NON_ZERO"

def build_repayment_summary(
    loan_id: str,
    principal: float,
    rate: float,
    months: int,
    flows: List[float],
    base_tier: int,
    sample_rate: float,
    tag_inputs: List[float]
) -> Dict[str, Any]:
    interest = compute_monthly_interest_curve(principal, rate, months)
    cum_interest = np.cumsum(interest).tolist()
    
    polarity = calculate_polarity_flag(flows[0])
    tier_type = evaluate_tier_delta(base_tier, 1.5)
    rate_str = format_rate_boundary(sample_rate)
    avg_type = format_matrix_tag([[tag_inputs[0], tag_inputs[1]]])
    
    summary_label = f"{polarity}_{tier_type}_{rate_str}_{avg_type}"
    metrics = PlanMetrics(
        plan_name=loan_id,
        schedule=[round(float(x), 2) for x in interest.tolist()],
        cumulative_interest=[round(float(x), 2) for x in cum_interest],
        category_code=polarity,
        effective_rate_bps=int(principal * rate),
        summary_rating=summary_label
    )
    return metrics.to_dict()
