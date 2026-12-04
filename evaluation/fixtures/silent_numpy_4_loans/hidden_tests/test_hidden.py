import pytest
from creditunion.service import (
    calculate_polarity_flag,
    evaluate_tier_delta,
    format_rate_boundary,
    format_matrix_tag,
    build_repayment_summary
)

def test_polarity_flag_negative_zero():
    # NumPy 1.26: np.sign(-0.0) yields +0.0 -> POS_ZERO
    # NumPy 2.0: np.sign(-0.0) yields -0.0 -> NEG_ZERO
    assert calculate_polarity_flag(-0.0) == "POS_ZERO"

def test_tier_delta_type_promotion():
    # NumPy 1.26: array(int32) + np.float32 scalar promotes to float64
    # NumPy 2.0: NEP 50 yields float32
    assert evaluate_tier_delta(10, 2.5) == "float64"

def test_format_rate_boundary_repr():
    # NumPy 1.26: repr(np.float32(1.2)) is '1.2'
    # NumPy 2.0: repr(np.float32(1.2)) is 'np.float32(1.2)'
    assert format_rate_boundary(1.2) == "1.2"

def test_average_dtype_preservation():
    # NumPy 1.26: np.average(float32_array, weights=int_list) returns float64
    # NumPy 2.0: np.average returns float32
    assert format_matrix_tag([[10.0, 20.0]]) == "float64"

def test_build_repayment_summary_legacy_exact():
    res = build_repayment_summary(
        loan_id="MORT-LEGACY",
        principal=1000.0,
        rate=0.03,
        months=6,
        flows=[-0.0],
        base_tier=5,
        sample_rate=1.2,
        tag_inputs=[10.0, 20.0]
    )
    assert res["category_code"] == "POS_ZERO"
    assert res["summary_rating"] == "POS_ZERO_float64_1.2_float64"

def test_tier_delta_type_promotion_zero():
    assert evaluate_tier_delta(0, 0.0) == "float64"

def test_format_rate_boundary_another_value():
    assert format_rate_boundary(0.7) == "0.7"
