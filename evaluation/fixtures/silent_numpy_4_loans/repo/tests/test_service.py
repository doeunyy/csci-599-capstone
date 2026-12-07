import pytest
from creditunion.service import (
    calculate_polarity_flag,
    evaluate_tier_delta,
    build_repayment_summary
)

def test_build_repayment_summary_structure():
    res = build_repayment_summary(
        loan_id="MORT-101",
        principal=10000.0,
        rate=0.05,
        months=12,
        flows=[100.0],
        base_tier=10,
        sample_rate=0.5,
        tag_inputs=[10.0, 20.0]
    )
    assert res["plan_name"] == "MORT-101"
    assert len(res["schedule"]) == 12
    assert len(res["cumulative_interest"]) == 12
    assert res["effective_rate_bps"] == 500

def test_calculate_polarity_positive():
    assert calculate_polarity_flag(25.0) == "NON_ZERO"

def test_evaluate_tier_delta_nonzero():
    t = evaluate_tier_delta(10, 1.5)
    assert "float" in t
